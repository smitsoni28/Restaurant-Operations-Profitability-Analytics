import hashlib
import shutil
import sys
from collections import Counter
from math import ceil
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg
import pytest
from openpyxl import load_workbook

# Keep the console-script invocation working without installing the project as a package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import (CASHIER_ORDERS_PER_HOUR, CLOSE, COOK_ITEMS_PER_HOUR, DSN, OPEN, ROLE_WAGES, ROOT, SEED,
                        SHIFT_MAX, SHIFT_MIN, TEST_START, WEEKLY_BUDGET)
from src.excel_output import recalculate
from src import forecast as forecasting
from src.generate_data import generate
from src.load import TABLES, analysis_queries, load_if_changed, validate
from src.optimize import optimize, solve_week


@pytest.fixture(scope="module")
def database():
    with psycopg.connect(DSN) as conn:
        conn.execute("SET search_path = restaurant, public")
        yield conn


def test_reproducible_csvs(tmp_path):
    generate(tmp_path, SEED)
    for name in TABLES:
        file = f"{name}.csv"
        expected = hashlib.sha256((ROOT / "data" / file).read_bytes()).hexdigest()
        assert hashlib.sha256((tmp_path / file).read_bytes()).hexdigest() == expected, name


def test_data_shape_and_kpis(database):
    counts = database.execute("""
        SELECT (SELECT COUNT(*) FROM branches), (SELECT COUNT(*) FROM products),
               (SELECT COUNT(*) FROM employees), (SELECT COUNT(DISTINCT month) FROM calendar),
               (SELECT COUNT(*) FROM orders), (SELECT COUNT(*) FROM order_items)
    """).fetchone()
    assert counts[:5] == (3, 30, 40, 12, 100_000)
    assert 265_000 <= counts[5] <= 295_000
    revenue, food = database.execute("""
        SELECT SUM(revenue), SUM(food_cost) / SUM(revenue) FROM v_hourly
    """).fetchone()
    assert 2_250_000 <= revenue <= 2_600_000
    assert .29 <= food <= .33
    for role, wage in database.execute("SELECT role, hourly_rate FROM employees"):
        assert float(wage) == ROLE_WAGES[role]
    changed = database.execute("""
        SELECT employee_id, EXTRACT(ISODOW FROM start_ts)
        FROM shifts GROUP BY 1, 2
        HAVING COUNT(DISTINCT (start_ts::time, end_ts::time, role)) > 1
    """).fetchone()
    assert changed is None


def test_validations_queries_and_csvs(database):
    validate(database)
    queries = analysis_queries()
    assert list(queries) == [f"Q{i:02}" for i in range(1, 23)]
    for key, query in queries.items():
        result = database.execute(query)
        frame = pd.read_csv(ROOT / "docs" / "query_results" / f"{key}.csv")
        assert result.rowcount > 0, key
        assert len(frame) == result.rowcount, key


def test_workbook_and_report(database):
    workbook = load_workbook(ROOT / "excel" / "restaurant_analysis.xlsx")
    assert workbook.sheetnames == [
        "README", "Data", "ProductList", "ProductData", "Lookup", "Branch_Comparison", "Monthly", "Charts", "Pivot",
        "Scenario",
    ]
    assert "SYNTHETIC DATA" in workbook["README"]["A2"].value
    data = workbook["Data"]
    assert data.tables["CategoryMonth"].ref == "A1:G181"
    assert data.tables["BranchMonth"].ref == "I1:R37"
    expected, contribution = database.execute("SELECT SUM(revenue), SUM(contribution) FROM v_hourly").fetchone()
    assert sum(data[f"E{i}"].value for i in range(2, 182)) == pytest.approx(float(expected))
    assert sum(data[f"L{i}"].value for i in range(2, 38)) == pytest.approx(float(expected))
    assert workbook.defined_names["ProductNames"].attr_text == "'ProductList'!$A$2:$A$31"
    assert len(workbook["Lookup"].data_validations.dataValidation) == 1
    assert workbook["Lookup"]["B2"].value.startswith("=IFERROR(INDEX(")
    assert workbook["Branch_Comparison"]["B2"].value.startswith("=SUMIFS(")
    assert workbook["Monthly"]["B2"].value.startswith("=SUMIFS(")
    assert len(workbook["Charts"]._charts) == 2
    pivot, = workbook["Pivot"]._pivots
    assert pivot.cache.cacheSource.worksheetSource.ref == "I1:R37"
    assert pivot.cache.recordCount == len(pivot.cache.records.r) == 36
    assert pivot.dataFields[0].subtotal == "sum"
    assert workbook["Scenario"]["D7"].data_type == workbook["Scenario"]["D12"].data_type == "f"
    calculated = load_workbook(ROOT / "excel" / "restaurant_analysis.xlsx", data_only=True)
    for sheet in workbook:
        for row in sheet:
            for cell in row:
                cached = calculated[sheet.title][cell.coordinate]
                assert cached.data_type != "e", f"{sheet.title}!{cell.coordinate}"
                if cell.data_type == "f":
                    assert cached.value is not None, f"{sheet.title}!{cell.coordinate}"
    assert calculated["Pivot"]["B5"].value == pytest.approx(float(expected))
    assert sum(calculated["Branch_Comparison"][f"B{i}"].value for i in range(2, 5)) == pytest.approx(float(expected))
    assert sum(cell.value for row in calculated["Monthly"]["B2:D13"] for cell in row) == pytest.approx(float(expected))
    assert calculated["Scenario"]["D7"].value == pytest.approx(float(expected))
    assert calculated["Scenario"]["D12"].value == pytest.approx(float(contribution))
    calculated.close()
    workbook.close()
    report = (ROOT / "docs" / "management_report.md").read_text(encoding="utf-8")
    assert "SYNTHETIC DATA" in report
    assert [line[3:].split("**")[1] for line in report.splitlines() if line[:1].isdigit()] == [
        "Staffing", "Pricing", "Waste", "Weakest branch", "Quiet-day promotion"
    ]


def test_safe_load_hash_and_failed_reset(database, tmp_path):
    shutil.copytree(ROOT / "data", tmp_path, dirs_exist_ok=True)
    with database.transaction():
        assert load_if_changed(database, tmp_path) is False
    original, = database.execute("SELECT data_hash FROM load_manifest").fetchone()
    (tmp_path / "orders.csv").write_text("invalid header\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="--reset"), database.transaction():
        load_if_changed(database, tmp_path)
    with pytest.raises(psycopg.Error), database.transaction():
        load_if_changed(database, tmp_path, reset=True)
    assert database.execute("SELECT data_hash FROM load_manifest").fetchone() == (original,)
    assert database.execute("SELECT COUNT(*) FROM orders").fetchone() == (100_000,)


def test_scenario_recalculates_changed_inputs(database, tmp_path):
    source, output = tmp_path / "input.xlsx", tmp_path / "calculated.xlsx"
    workbook = load_workbook(ROOT / "excel" / "restaurant_analysis.xlsx")
    for cell, driver in zip(("B2", "B3", "B4", "B5"), (.05, -.10, .02, .04), strict=True):
        workbook["Scenario"][cell] = driver
    workbook.save(source)
    workbook.close()
    recalculate(source, output)
    cached = load_workbook(output, data_only=True)
    revenue, food, other, wages, waste = map(float, database.execute("""
        SELECT SUM(revenue), SUM(food_cost), SUM(other_cost), SUM(labour_cost), SUM(waste_cost) FROM v_hourly
    """).fetchone())
    adjusted = revenue * 1.05 * .9
    contribution = adjusted - food * .9 * 1.02 - other * 1.05 * .9 - wages * 1.04 - waste
    assert cached["Scenario"]["D7"].value == pytest.approx(adjusted)
    assert cached["Scenario"]["D12"].value == pytest.approx(contribution)
    cached.close()


def test_forecast_selection_and_no_leakage(database, tmp_path, monkeypatch):
    rows = database.execute("""
        WITH items AS (SELECT branch, date, hour, SUM(quantity) AS units FROM v_sales_lines GROUP BY 1, 2, 3)
        SELECT h.branch, h.date, h.hour, h.orders, COALESCE(i.units, 0)
        FROM v_hourly h LEFT JOIN items i USING (branch, date, hour) ORDER BY 1, 2, 3
    """).fetchall()
    history = pd.DataFrame(rows, columns=["branch", "date", "hour", "orders", "items"])
    holdout = pd.to_datetime(history.date) >= TEST_START
    changed = history.copy()
    changed.loc[holdout, ["orders", "items"]] += 1000
    calls = []
    predict = forecasting.predict

    def observe(model, training, slots, cutoff):
        assert list(slots.columns) == forecasting.SLOT
        calls.append((model, str(training.date.min().date()), str(training.date.max().date()),
                      str(cutoff.date()), len(slots)))
        return predict(model, training, slots, cutoff)

    monkeypatch.setattr(forecasting, "predict", observe)
    _, metric = forecasting.fit_forecast(history, tmp_path)
    validation = metric[metric.phase == "validation"]
    expected_model = validation.groupby("model").wape.mean().idxmin()
    year = TEST_START[:4]
    assert calls == [
        ("eight_week_mean", f"{year}-01-01", f"{year}-06-30", f"{year}-07-01", 92 * 11 * 3),
        ("hist_gradient_boosting", f"{year}-01-01", f"{year}-06-30", f"{year}-07-01", 92 * 11 * 3),
        (expected_model, f"{year}-01-01", f"{year}-09-30", TEST_START, 92 * 11 * 3),
    ]
    changed_forecast, changed_metric = forecasting.fit_forecast(changed, tmp_path)
    pd.testing.assert_frame_equal(validation, changed_metric[changed_metric.phase == "validation"])
    pd.testing.assert_frame_equal(metric, pd.read_csv(ROOT / "docs" / "forecast_metrics.csv"))
    saved = pd.read_csv(ROOT / "tableau" / "data" / "forecast_vs_actual.csv")
    assert len(saved) == 92 * 11 * 3 and saved.date.min() == TEST_START
    assert not saved.duplicated(["branch", "date", "hour"]).any()
    test_metrics = metric[metric.phase == "test"]
    assert set(saved.model) == set(changed_forecast.model) == set(test_metrics.model) == {expected_model}
    assert len(validation) == 4 and len(test_metrics) == 2
    for target in ("orders", "items"):
        assert np.allclose(saved[f"forecast_{target}"], changed_forecast[f"forecast_{target}"]), target
        for model in set(validation.model) - {expected_model}:
            assert saved[f"{model}_{target}"].isna().all()
        assert np.array_equal(saved[f"forecast_{target}"], saved[f"{expected_model}_{target}"]), target
        assert np.array_equal(saved[f"actual_{target}"], history.loc[holdout, target]), target
        errors = (saved[f"actual_{target}"] - saved[f"forecast_{target}"]).abs()
        score = test_metrics.loc[test_metrics.target == target].iloc[0]
        assert errors.mean() == pytest.approx(score.mae)
        assert errors.sum() / saved[f"actual_{target}"].sum() == pytest.approx(score.wape)
        changed_score = changed_metric.loc[(changed_metric.phase == "test") & (changed_metric.target == target)].iloc[0]
        assert changed_score.mae != pytest.approx(score.mae)


def test_holdout_actuals_do_not_change_rosters(database, tmp_path):
    forecasts = pd.read_csv(ROOT / "tableau" / "data" / "forecast_vs_actual.csv", parse_dates=["date"])
    comparison = pd.read_csv(ROOT / "tableau" / "data" / "roster_comparison.csv", parse_dates=["week_start"])
    solved = comparison.loc[comparison.status.isin(["OPTIMAL", "FEASIBLE"])].iloc[0]
    week_start = solved.week_start
    week = forecasts.loc[(forecasts.branch == solved.branch) & (forecasts.date >= week_start)
                         & (forecasts.date < week_start + pd.Timedelta(weeks=1))]
    changed = week.assign(actual_orders=week.actual_orders + 1000, actual_items=week.actual_items + 1000)
    original = optimize(database, week, tmp_path, tmp_path)
    saved = (tmp_path / "schedules.csv").read_bytes()
    updated = optimize(database, changed, tmp_path, tmp_path)
    assert (tmp_path / "schedules.csv").read_bytes() == saved
    pd.testing.assert_frame_equal(original.drop(columns="actual_gap_hours"), updated.drop(columns="actual_gap_hours"))
    assert (updated.actual_gap_hours > original.actual_gap_hours).all()


def test_saved_roster_constraints_and_scores(database):
    forecast = pd.read_csv(ROOT / "tableau" / "data" / "forecast_vs_actual.csv", parse_dates=["date"])
    forecast["week_start"] = forecast.date.dt.to_period("W-SUN").dt.start_time.dt.date
    forecast["date"] = forecast.date.dt.date
    schedule = pd.read_csv(ROOT / "docs" / "schedules.csv", parse_dates=["date", "week_start"])
    assert (schedule.week_start == schedule.date.dt.to_period("W-SUN").dt.start_time).all()
    for column in ("date", "week_start"):
        schedule[column] = schedule[column].dt.date
    assert not schedule.duplicated(["roster", "employee_id", "date", "hour"]).any()
    comparison = pd.read_csv(ROOT / "tableau" / "data" / "roster_comparison.csv", parse_dates=["week_start"])
    comparison["week_start"] = comparison.week_start.dt.date
    people = {e: (branch, int(rate * 100), limit) for e, branch, rate, limit in database.execute(
        "SELECT employee_id, branch_id, hourly_rate, weekly_max FROM employees")}
    skills = set(database.execute("SELECT employee_id, role FROM employee_skills").fetchall())
    available = {(e, d): (start, end) for e, d, start, end in database.execute("SELECT * FROM availability")}
    baseline = set(database.execute("""
        SELECT branch_id, employee_id, h::date, EXTRACT(HOUR FROM h)::int, role
        FROM shifts CROSS JOIN LATERAL generate_series(start_ts, end_ts - interval '1 hour', interval '1 hour') h
        WHERE start_ts >= %s::date
    """, (TEST_START,)).fetchall())
    assert set(schedule.loc[schedule.roster == "baseline",
               ["branch", "employee_id", "date", "hour", "role"]].itertuples(index=False, name=None)) == baseline
    carry = Counter(dict(database.execute("""
        SELECT employee_id, (SUM(EXTRACT(EPOCH FROM end_ts - start_ts)) / 3600)::int
        FROM shifts WHERE start_ts >= date_trunc('week', %s::date::timestamp) AND start_ts < %s::date
        GROUP BY employee_id
    """, (TEST_START, TEST_START)).fetchall()))
    assert not comparison.duplicated(["branch", "week_start", "roster"]).any()
    expected_weeks = set(zip(forecast.branch, forecast.week_start))
    assert len(comparison) == 2 * len(expected_weeks)
    assert set(zip(comparison.branch, comparison.week_start)) == expected_weeks
    solved = 0
    for row in comparison.itertuples(index=False):
        roster = schedule[(schedule.branch == row.branch) & (schedule.week_start == row.week_start)
                          & (schedule.roster == row.roster)]
        if row.status not in {"FIXED", "OPTIMAL", "FEASIBLE"}:
            assert row.roster == "optimized" and roster.empty and isinstance(row.reason, str)
            assert pd.isna(row.hours) and pd.isna(row.cost_eur)
            continue
        solved += row.roster == "optimized"
        slots = forecast[(forecast.branch == row.branch) & (forecast.week_start == row.week_start)]
        assert set(roster.date) == set(slots.date)
        committed = carry if str(row.week_start) < TEST_START else Counter()
        for (employee, day), shift in roster.groupby(["employee_id", "date"]):
            hours = sorted(shift.hour)
            start, end = available[employee, day.isoweekday()]
            assert SHIFT_MIN <= len(hours) <= SHIFT_MAX
            assert hours == list(range(hours[0], hours[-1] + 1))
            assert OPEN <= start <= hours[0] <= hours[-1] < end <= CLOSE
            assert people[employee][0] == row.branch
            assert all((employee, role) in skills for role in shift.role)
        weekly = Counter(roster.employee_id)
        for employee in set(weekly) | set(committed):
            assert weekly[employee] + committed[employee] <= people[employee][2]
        cost = sum(people[e][1] for e in roster.employee_id)
        prior = sum(people[e][1] * h for e, h in committed.items() if people[e][0] == row.branch)
        assert cost + prior <= WEEKLY_BUDGET[row.branch] * 100
        assert row.cost_eur == pytest.approx(cost / 100) and row.hours == len(roster)
        coverage = Counter(zip(roster.date, roster.hour, roster.role))
        for demand in ("forecast", "actual"):
            gaps = 0
            for slot in slots.itertuples(index=False):
                for role, item, capacity in (("Cook", "items", COOK_ITEMS_PER_HOUR),
                                             ("Cashier", "orders", CASHIER_ORDERS_PER_HOUR)):
                    needed = max(1, ceil(getattr(slot, f"{demand}_{item}") / capacity))
                    staff = coverage[slot.date, slot.hour, role]
                    assert staff >= 1
                    gaps += max(needed - staff, 0)
            assert getattr(row, f"{demand}_gap_hours") == gaps
            if demand == "forecast":
                assert row.forecast_constraints_ok == (gaps == 0)
                if row.roster == "optimized":
                    assert gaps == 0
    assert solved > 0


def test_infeasible_week_names_conflicting_rules():
    day = pd.Timestamp(TEST_START).date()
    demand = {(day, hour, "Cook"): 1 for hour in range(OPEN, OPEN + 3)}
    status, reason, roster = solve_week(demand, {1: (1_600, 36, ("Cook",))},
                                       {(1, day.isoweekday()): (OPEN, OPEN + 3)}, Counter(), 0)
    assert status == "INFEASIBLE" and "budget" in reason and not roster
