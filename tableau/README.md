# Tableau extracts

**Tableau Public link** · Pending.

Run `python run.py` from the project root to generate these data sources.

| File | Grain | Use |
|---|---|---|
| `data/sales_lines.csv` | One order line | Menu mix, basket size and sales margin |
| `data/hourly.csv` | One branch, date and hour | Demand, staffing, waste and contribution |
| `data/forecast_vs_actual.csv` | One holdout branch, date and hour | Selected forecast and observed orders and item units |
| `data/roster_comparison.csv` | One holdout branch, week and roster | Cost, hours, forecast and actual gaps, and solver status |

Parse `date` as a date and `hour` as a whole number. Set monetary measures to EUR. Both sources share `branch`, `date` and weekday fields. Keep them as separate sources or relate them at branch–date–hour when a visualization needs both. A physical join at line grain repeats hourly costs.

## Screenshots

- Branch scorecard · Pending
- Weekday and hour demand · Pending
- Product margin and popularity · Pending

See [build steps](BUILD_STEPS.md) for forecast and roster views.
