# BUILD SPEC: restaurant-operations-bi

## Agent rules (save tokens)
- Build everything below. Do not ask questions; pick the simplest option.
- Do not read LEARNING_GUIDE.md. Never print CSVs, datasets or whole query results.
- Write each file once. Keep code short, typed, with one-line "why" comments.
- Verify with `python run.py` and `pytest -q`. On failure read only the last 30 lines.
- Do not build Tableau files (.twb). Do not push to GitHub.
- Final reply: max 10 lines.

## Stack
Python 3.11+, pandas, numpy, psycopg[binary], openpyxl, pytest. PostgreSQL 17 in Docker.

## Files
```
docker-compose.yml   # postgres:17, host port 5433, db/user/password = bi (local only), healthcheck
requirements.txt  .gitignore  README.md  run.py
src/config.py generate_data.py load.py export.py build_excel.py report.py
sql/schema.sql views.sql data_validation.sql business_analysis.sql
tests/test_project.py
docs/data_dictionary.md  (management_report.md and query_results/ are generated)
tableau/README.md  (placeholder for public link and screenshots)
excel/
```
.gitignore: data/*.csv, tableau/data/, .venv/, __pycache__/

## run.py (one command, idempotent)
`docker compose up -d --wait` → generate → recreate schema → load with COPY → views → validation (fail if any check returns rows) → run queries, save each to docs/query_results/QNN.csv → export Tableau CSVs → Excel → report. Print one line per step.

## Data (all values in config.py, numpy default_rng(42))
Synthetic, calendar year 2025, EUR. Say "SYNTHETIC DATA" in README, report and Excel.
- branches: A, B, C. Order share .39/.34/.27.
- 52,000 orders, 1–5 lines each (mean 2.8), quantity mean 1.4. Result must be 50,000+ lines.
- Open 11:00–22:00 (hour slots 11..21). Peaks 12–13 and 18–20. Fri–Sun demand x1.3. Summer and December higher, Jan–Feb lower.
- Discounts: about 10% of lines, 20–40% off (about 3% of gross sales).
- 30 products, 6 per category:

| category | avg price | ingredient cost / price | unit-sales share |
|---|---|---|---|
| Burgers | 8.00 | .35 | .20 |
| Wraps | 7.50 | .28 | .14 |
| Meals | 12.00 | .40 | .16 |
| Fries | 3.80 | .14 | .24 |
| Drinks | 3.00 | .18 | .26 |

  Vary products within a category by about ±10%. Include a few popular, low-margin items.
- 20 ingredients with unit cost; recipes give each product 2–4 ingredients whose costs sum to its ingredient cost.
- 40 employees (A 15, B 13, C 12): Manager, Cook, Cashier. Whole-hour shifts of 3–8 h, no overlaps.
- Staff needed per hour 11..21, weekdays: 1,2,2,2,1,1,2,3,3,2,1. Fri–Sun add 1 at 13,18,19,20. Deliberately add 1 extra in branch C, Mon–Thu, 14–17.
- Hourly rates: start 13.90–19.00, then scale all so total labour = 28% of total revenue. Branch C ends slightly higher in labour %.
- inventory: weekly per branch per ingredient. used = sales x recipes; wasted = used x rate (perishables 6–12%, others 1–3%; total waste cost about 3% of revenue); purchased = used + wasted.

## Schema (PK, FK, NOT NULL, CHECK on all)
branches, products, ingredients, recipes, employees, shifts(employee, branch, start_ts, end_ts),
orders(order_id, order_ts, branch_id), order_items(order_id, line_no, product_id, quantity, unit_price, unit_cost, discount, other_cost),
inventory(week_start, branch_id, ingredient_id, purchased_qty, used_qty, wasted_qty, unit_cost), calendar(date, weekday_num, weekday, month, is_weekend)

## KPI definitions (use exactly)
- revenue = quantity*unit_price − discount
- food_cost = quantity*unit_cost
- other_cost = 13% of revenue (5% packaging + 8% payment/delivery fees)
- waste_cost = wasted_qty*unit_cost
- labour_cost = hours*hourly_rate
- contribution = revenue − food_cost − other_cost − labour_cost − waste_cost (NOT net profit; no overheads)
- contribution_margin = contribution/revenue
- product_margin = (revenue − food_cost − other_cost)/revenue (excludes labour and waste)
- avg order value = revenue/distinct orders; food %, labour % = cost/revenue; sales per labour hour = revenue/labour hours

## Views
- v_sales_lines: line grain with date, hour, weekday_num, weekday, month, branch, order_id, product, category, quantity, revenue, food_cost, other_cost.
- v_hourly: branch-date-hour grain: revenue, orders, food_cost, other_cost, labour_hours, labour_cost, waste_cost, contribution.
  Aggregate sales and shifts SEPARATELY, then FULL JOIN (avoid duplicated rows). Expand shifts with generate_series. Spread each branch-week waste cost over that week's hours by revenue share (clip weeks to 2025 so no waste is lost).

## business_analysis.sql
Each query starts `-- QNN: title` and a comment saying the business meaning. Use CTEs and window functions.
01 contribution ranking by branch; 02 KPI scorecard by branch; 03 monthly revenue with MoM %; 04 3-month rolling revenue;
05 high-revenue low-margin products; 06 product rank within category; 07 menu matrix (popularity x margin); 08 Pareto revenue share;
09 sales by hour; 10 weekday x hour demand; 11 weekday vs weekend; 12 overstaffed slots (branch-weekday-hour sales per labour hour < 60% of branch median);
13 understaffed slots (> 150% of median); 14 labour % by branch and month; 15 labour effect on contribution (by labour % quartile of branch-days);
16 top waste ingredients; 17 waste by branch and month; 18 price candidates (units above median, margin below menu average; show +5% price gain at 0% and −5% volume);
19 discount impact by branch; 20 average order value and basket size by daypart; 21 best and worst 10 days; 22 employee hours and cost.

## data_validation.sql
Queries that return bad rows only: orphans, orders without lines, negative values, discount > gross, shifts outside opening or overlapping, duplicate keys, v_hourly revenue/labour totals differing from base tables by > 0.01.

## export.py
tableau/data/sales_lines.csv = v_sales_lines; hourly.csv = v_hourly plus weekday_num, weekday. Same column names for branch, date, weekday.

## build_excel.py → excel/restaurant_analysis.xlsx
Sheets: README, Data (branch-month-category summary as an Excel table), ProductList, ProductData (product totals), Lookup (dropdown + `_xlfn.XLOOKUP`), Branch_Comparison (SUMIFS formulas), Monthly (SUMIFS), Charts (native openpyxl bar and line charts), Pivot (instructions cell only; user inserts the PivotTable).
Labour, waste and contribution appear only at branch-month level (separate table BranchMonth), never split by category.

## report.py → docs/management_report.md
One page: KPI table, then exactly five recommendations computed from query results: staffing (Q12), pricing (Q18), waste (Q16), weakest branch (Q01/Q14), quiet-day promotion (Q11). Each: finding with number, action, estimated EUR/year with stated assumption, how to measure. If a query finds nothing, say so; never invent numbers.

## Tests / done when
- Same seed gives identical CSVs; 3 branches, 30 products, 40 employees, 12 months, 50,000+ lines.
- Revenue 1.15–1.35M; food % 29–33; labour % 27–29; contribution margin 21–29%.
- Validation returns no rows; 22 queries run and return rows; Excel and report exist.
- If a range fails, adjust only config.py.

## README.md
Problem, synthetic-data notice, diagram (mermaid), quickstart, KPI table, folder map, Tableau link placeholder, limitations.
