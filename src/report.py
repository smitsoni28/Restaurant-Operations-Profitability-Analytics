from pathlib import Path

import pandas as pd

from src import config as c


def eur(value: float) -> str:
    return f"€{value:,.0f}" if value >= 0 else f"−€{-value:,.0f}"


def build_report(results: Path, target: Path, metrics: pd.DataFrame, rosters: pd.DataFrame) -> None:
    def query(number: int) -> pd.DataFrame:
        return pd.read_csv(results / f"Q{number:02}.csv")

    score = query(2).set_index("branch")
    total = score.sum(numeric_only=True)
    revenue = total.revenue
    lines = [
        f"# Restaurant operations | {c.YEAR}",
        "",
        "**SYNTHETIC DATA** · EUR · Contribution excludes overheads.",
        "",
        "| Revenue | Orders | Avg. order | Food % | Labour % | Waste | Contribution | Margin | Sales/labour hr |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        f"| {eur(revenue)} | {total.orders:,.0f} | €{revenue / total.orders:,.2f} | "
        f"{total.food_cost / revenue:.1%} | {total.labour_cost / revenue:.1%} | {eur(total.waste_cost)} | "
        f"{eur(total.contribution)} | {total.contribution / revenue:.1%} | "
        f"{eur(revenue / total.labour_hours)} |",
        "", "## Holdout forecast and rosters", "",
        "Both candidates train on January–June. The lower mean WAPE across orders and items in July–September "
        "selects the model. The winner refits on January–September and forecasts October–December. "
        "Test actuals are used only to score forecast error and roster coverage.",
        "", "| Period | Model | Target | MAE | WAPE | Selected |", "|---|---|---|---:|---:|---|",
    ]
    for row in metrics.itertuples(index=False):
        lines.append(f"| {row.phase.title()} | {row.model.replace('_', ' ')} | {row.target} | "
                     f"{row.mae:.2f} | {row.wape:.1%} | "
                     f"{'Yes' if row.selected else ''} |")
    solved = rosters[rosters.status.isin(["OPTIMAL", "FEASIBLE"])]
    baseline = rosters[rosters.roster == "baseline"]
    matched = baseline.merge(solved[["branch", "week_start"]], on=["branch", "week_start"])
    lines.extend(["", "| Roster | Branch-weeks | Cost | Paid hours | Forecast gap hours | Actual gap hours |",
                  "|---|---:|---:|---:|---:|---:|"])
    for label, rows in (("Baseline (all)", baseline), ("Baseline (matched)", matched), ("Optimized (matched)", solved)):
        if not rows.empty:
            lines.append(f"| {label} | {len(rows)} | {eur(rows.cost_eur.sum())} | {rows.hours.sum():,.0f} | "
                         f"{rows.forecast_gap_hours.sum():,.0f} | {rows.actual_gap_hours.sum():,.0f} |")
    structural = ["shifts_ok", "availability_and_skills_ok", "weekly_limits_ok", "budget_ok"]
    lines.extend(["", f"Baseline passed shift, qualification, availability, hour-limit and budget checks in "
                  f"{int(baseline[structural].all(axis=1).sum())}/{len(baseline)} branch-weeks. It met forecast "
                  f"coverage in {int(baseline.forecast_constraints_ok.sum())}/{len(baseline)}. "
                  f"CP-SAT proved optimality in {(solved.status == 'OPTIMAL').sum()}/{len(solved)} solved branch-weeks. "
                  "A gap hour is one missing worker in a specific role and hour. Actuals are used only for scoring.", ""])
    for row in rosters[(rosters.roster == "optimized") & ~rosters.status.isin(["OPTIMAL", "FEASIBLE"])].itertuples():
        lines.append(f"- Branch {row.branch}, week of {row.week_start}. {row.status}. {row.reason}.")
    lines.extend(["", "## Recommendations", ""])
    staffing = ("Review unsolved weeks before adopting a forecast-based roster."
                if matched.empty else
                f"Use the {len(solved)} matched branch-weeks to plan a prospective roster trial. "
                f"The change in holdout labour cost was {eur(solved.cost_eur.sum() - matched.cost_eur.sum())} "
                f"with {solved.actual_gap_hours.sum() - matched.actual_gap_hours.sum():+,.0f} actual gap hours. "
                "Track paid hours and service gaps before rollout.")
    prices = query(18)
    if prices.empty:
        pricing = ("Q18 found no products above median units and below menu margin. Keep current prices. "
                   "Estimated €0/year from this screen. Rerun the screen after the next menu review.")
    else:
        p = prices.iloc[0]
        pricing = (f"{p['product']} sold {p.units:,.0f} units at {p.product_margin:.1%} margin "
                   f"versus {p.menu_margin:.1%} for the menu. Trial a 5% net price increase. Estimated "
                   f"{eur(p.gain_flat_volume)}/year at flat volume or {eur(p.gain_volume_down_5pct)}/year at "
                   "5% lower volume, with food cost per unit and the fee rate steady. Track units, net price and product margin.")
    waste = query(16)
    if waste.empty:
        spoilage = ("Q16 returned no ingredient waste rows. Audit waste recording before changing ordering. "
                    "Annual impact is unestimated. Track recorded waste by ingredient.")
    else:
        w = waste.iloc[0]
        spoilage = (f"{w.ingredient} accounted for {eur(w.waste_cost)} in waste ({w.waste_share:.1%} of total). "
                    f"Trial smaller prep batches. Estimated {eur(w.waste_cost * .15)}/year if ingredient waste "
                    "cost falls 15% at current purchase prices. Track discarded quantity and stockouts.")
    ranking, monthly = query(1), query(14)
    branch_months = monthly[monthly.branch == ranking.iloc[-1].branch] if not ranking.empty else monthly.iloc[:0]
    if branch_months.empty:
        weakest = ("Q01 and Q14 did not identify a ranked branch with monthly labour costs. Check scorecard "
                   "coverage. Annual impact is unestimated. Track contribution and labour share by branch-month.")
    else:
        b = ranking.iloc[-1]
        share = branch_months.labour_cost.sum() / branch_months.revenue.sum()
        chain_share = total.labour_cost / revenue
        weakest = (f"Branch {b.branch} ranked last at {eur(b.contribution)} contribution ({b.contribution_margin:.1%}). "
                   f"Labour was {share:.1%} of sales versus {chain_share:.1%} chain-wide under the fixed roster rules. "
                   "Branch order shares were programmed. Review future service and contribution with the site manager.")
    demand = query(11).dropna(subset=["weekday"])
    if demand.empty:
        promotion = ("Q11 returned no individual trading days. Confirm daily reporting before promoting. "
                     "Annual impact is unestimated. Track daily orders and contribution.")
    else:
        d = demand.sort_values(["avg_daily_orders", "weekday_num"]).iloc[0]
        gain = d.revenue * .05 * (d.sales_margin - .05)
        promotion = (f"The programmed weekday/weekend demand profile produced an average of "
                     f"{d.avg_daily_orders:,.0f} orders on {d.weekday}, the lowest simulated weekday average. "
                     f"Trial a {d.weekday} offer against comparable dates. Estimated {eur(gain)}/year assuming "
                     "5% more sales at the current sales margin, offer spend of 5% of incremental revenue, "
                     "and steady labour and waste. Measure incremental orders and contribution after offer spend.")
    for i, (name, action) in enumerate(zip(
        ("Staffing", "Pricing", "Waste", "Weakest branch", "Quiet-day promotion"),
        (staffing, pricing, spoilage, weakest, promotion), strict=True
    ), 1):
        lines.extend([f"{i}. **{name}**. {action}", ""])
    target.write_text("\n".join(lines), encoding="utf-8")
