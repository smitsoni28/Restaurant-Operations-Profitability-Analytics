from collections import Counter, defaultdict
from datetime import date
from math import ceil
from pathlib import Path

import pandas as pd
from ortools.sat.python import cp_model
from psycopg import Connection

from src import config as c

COLUMNS = ["branch", "week_start", "employee_id", "date", "hour", "role"]


def solver() -> cp_model.CpSolver:
    engine = cp_model.CpSolver()
    engine.parameters.num_search_workers = 1
    engine.parameters.random_seed = c.SEED
    engine.parameters.max_deterministic_time = c.SOLVER_DETERMINISTIC_LIMIT
    return engine


def requirements(frame: pd.DataFrame, prefix: str) -> dict[tuple[date, int, str], int]:
    return {(r.date, r.hour, role): max(1, ceil(getattr(r, f"{prefix}_{target}") / capacity))
            for r in frame.itertuples(index=False)
            for role, target, capacity in (("Cook", "items", c.COOK_ITEMS_PER_HOUR),
                                            ("Cashier", "orders", c.CASHIER_ORDERS_PER_HOUR))}


def solve_week(need: dict, people: dict, windows: dict, carry: Counter,
               budget: int) -> tuple[str, str, list]:
    model = cp_model.CpModel()
    days = sorted({key[0] for key in need})
    coverage = defaultdict(list)
    employee_hours = defaultdict(list)
    assignments = []
    for employee, (_, _, roles) in people.items():
        for day in days:
            window = windows.get((employee, day.isoweekday()))
            if window is None:
                continue
            start, end = window
            work = [model.new_bool_var(f"w{employee}_{day}_{hour}") for hour in range(start, end)]
            starts = [model.new_bool_var(f"s{employee}_{day}_{hour}") for hour in range(start, end)]
            model.add_at_most_one(starts)
            model.add(sum(work) >= c.SHIFT_MIN * sum(starts))
            model.add(sum(work) <= c.SHIFT_MAX)
            # Every transition onto duty consumes the day's single shift start.
            for hour, on, previous, begin in zip(range(start, end), work, [0, *work[:-1]], starts):
                model.add(on <= previous + begin)
                if len(roles) == 1:
                    hourly = [(roles[0], on)]
                else:
                    hourly = [(role, model.new_bool_var(f"r{employee}_{day}_{hour}_{role}")) for role in roles]
                    model.add(sum(var for _, var in hourly) == on)
                for role, var in hourly:
                    coverage[day, hour, role].append(var)
                    assignments.append((employee, day, hour, role, var))
            employee_hours[employee].extend(work)

    constraint_groups = {name: model.new_bool_var(name) for name in (
        "forecast coverage with available qualified staff and legal shifts",
        "employee weekly hour limits including prior days",
        "branch weekly labour budget including prior days",
    )}
    cover, limits, spend = constraint_groups.values()
    for slot, minimum in need.items():
        model.add(sum(coverage[slot]) >= minimum).only_enforce_if(cover)
    for e, (_, limit, _) in people.items():
        model.add(sum(employee_hours[e]) + carry[e] <= limit).only_enforce_if(limits)
    cost = sum(wage * sum(employee_hours[e]) for e, (wage, _, _) in people.items())
    earlier_cost = sum(people[e][0] * hours for e, hours in carry.items())
    model.add(cost + earlier_cost <= budget).only_enforce_if(spend)
    # Forecast requirements are constant, so minimizing total hours breaks ties by excess.
    hours = sum(var for hourly in employee_hours.values() for var in hourly)
    diagnostic_model = model.clone()
    model.minimize(cost * (len(people) * len(days) * c.SHIFT_MAX + 1) + hours)
    for constraint in constraint_groups.values():
        model.add(constraint == 1)
    engine = solver()
    status = engine.solve(model)
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return engine.status_name(status), "", [(e, d, h, role) for e, d, h, role, var in assignments
                                                if engine.value(var)]
    if status == cp_model.INFEASIBLE:
        diagnostic_model.add_assumptions(constraint_groups.values())
        diagnostic = solver()
        if diagnostic.solve(diagnostic_model) == cp_model.INFEASIBLE:
            core = set(diagnostic.sufficient_assumptions_for_infeasibility())
            detail = ", ".join(name for name, flag in constraint_groups.items() if flag.index in core)
            return "INFEASIBLE", detail or "mandatory shift and availability rules conflict", []
        return "INFEASIBLE", "forecast coverage conflicts with staffing or budget constraints", []
    return engine.status_name(status), "no valid roster found within the deterministic solve limit", []


def summarize(rows: list, needed: dict, actual: dict, people: dict, windows: dict,
              carry: Counter, budget: int) -> dict:
    by_day, counts, worked = defaultdict(list), Counter(), Counter(carry)
    for e, day, hour, role in rows:
        by_day[e, day].append(hour)
        counts[day, hour, role] += 1
        worked[e] += 1
    shifts_ok = all(c.SHIFT_MIN <= len(hours) <= c.SHIFT_MAX and
                    sorted(hours) == list(range(min(hours), max(hours) + 1))
                    for hours in by_day.values())
    availability_ok = all((e, day.isoweekday()) in windows and
                          windows[e, day.isoweekday()][0] <= hour < windows[e, day.isoweekday()][1]
                          and role in people[e][2] for e, day, hour, role in rows)
    limits_ok = all(worked[e] <= limit for e, (_, limit, _) in people.items())
    budget_ok = sum(people[e][0] * hours for e, hours in worked.items()) <= budget
    forecast_gaps = sum(max(0, count - counts[slot]) for slot, count in needed.items())
    actual_gaps = sum(max(0, count - counts[slot]) for slot, count in actual.items())
    return dict(cost_eur=sum(people[e][0] for e, *_ in rows) / 100, hours=len(rows),
                forecast_gap_hours=forecast_gaps, actual_gap_hours=actual_gaps, shifts_ok=shifts_ok,
                availability_and_skills_ok=availability_ok, weekly_limits_ok=limits_ok, budget_ok=budget_ok,
                forecast_constraints_ok=shifts_ok and availability_ok and limits_ok and budget_ok and not forecast_gaps)


def optimize(conn: Connection, forecasts: pd.DataFrame, tableau: Path, docs: Path) -> pd.DataFrame:
    crew = defaultdict(dict)
    for branch, employee, wage, cap, roles in conn.execute("""
        SELECT branch_id, employee_id, (hourly_rate * 100)::int, weekly_max, array_agg(s.role ORDER BY s.role)
        FROM employees JOIN employee_skills s USING (employee_id)
        GROUP BY branch_id, employee_id, hourly_rate, weekly_max ORDER BY branch_id, employee_id
    """):
        crew[branch][employee] = (wage, cap, roles)
    windows = {(e, weekday): (start, end) for e, weekday, start, end in conn.execute("SELECT * FROM availability")}
    baseline = defaultdict(list)
    for branch, week, employee, day, hour, role in conn.execute("""
        SELECT branch_id, date_trunc('week', h)::date, employee_id, h::date, EXTRACT(HOUR FROM h)::int, role
        FROM shifts CROSS JOIN LATERAL generate_series(start_ts, end_ts - interval '1 hour', interval '1 hour') h
        WHERE start_ts >= date_trunc('week', %s::date::timestamp)
        ORDER BY branch_id, h, employee_id
    """, (c.TEST_START,)):
        baseline[branch, week].append((employee, day, hour, role))
    frame = forecasts.assign(week_start=forecasts.date.dt.to_period("W-SUN").dt.start_time.dt.date,
                             date=forecasts.date.dt.date)
    schedules, comparison = [], []
    for (branch, week), slots in frame.groupby(["branch", "week_start"]):
        need = requirements(slots, "forecast")
        people = crew[branch]
        budget = c.WEEKLY_BUDGET[branch] * 100
        first = slots.date.min()
        original = [row for row in baseline[branch, week] if row[1] >= first]
        carry = Counter(row[0] for row in baseline[branch, week] if row[1] < first)
        status, reason, optimized = solve_week(need, people, windows, carry, budget)
        # Actual demand is only read for scoring after the solve.
        actual = requirements(slots, "actual")
        for label, rows, state, detail in (("baseline", original, "FIXED", ""),
                                           ("optimized", optimized, status, reason)):
            record = dict(branch=branch, week_start=week, roster=label, status=state, reason=detail)
            if label == "baseline" or status in ("OPTIMAL", "FEASIBLE"):
                record.update(summarize(rows, need, actual, people, windows, carry, budget))
                schedules.extend((branch, week, *row, label) for row in rows)
            comparison.append(record)
    result = pd.DataFrame(comparison)
    result.to_csv(tableau / "roster_comparison.csv", index=False)
    pd.DataFrame(schedules, columns=[*COLUMNS, "roster"]).to_csv(docs / "schedules.csv", index=False)
    return result
