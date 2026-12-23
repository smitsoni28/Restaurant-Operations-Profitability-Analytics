# Data dictionary

PostgreSQL schema `restaurant` stores synthetic 2025 activity in EUR. Dates and timestamps use the modeled branch's local clock. ISO weekdays run Monday (1) through Sunday (7), with Friday through Sunday classified as weekend demand.

## Base tables

| Table | Grain and key | Fields |
|---|---|---|
| `branches` | One branch · `branch_id` | Branch code A, B or C |
| `products` | One menu item · `product_id` | `product` name, `category`, list `unit_price`, recipe `unit_cost` |
| `ingredients` | One ingredient · `ingredient_id` | `ingredient` name, `unit_cost` per modeled unit, `perishable` flag |
| `recipes` | One item–ingredient pair · `product_id, ingredient_id` | `quantity` of ingredient per menu unit |
| `employees` | One employee · `employee_id` | Assigned `branch_id`, home `role`, fixed `hourly_rate`, `weekly_max` hours |
| `employee_skills` | One employee–role pair | `employee_id`, qualified service `role` |
| `availability` | One employee–ISO weekday | `employee_id`, `weekday_num`, inclusive `start_hour`, exclusive `end_hour`. Missing days are unavailable. |
| `shifts` | One baseline employee shift · `employee_id, start_ts` | `branch_id`, inclusive `start_ts`, exclusive `end_ts`, assigned service `role` |
| `orders` | One order · `order_id` | Local `order_ts`, `branch_id` |
| `order_items` | One order line · `order_id, line_no` | `product_id`, `quantity`, recorded `unit_price` and `unit_cost`, line-level `discount` and `other_cost` |
| `inventory` | One branch–week–ingredient row · `week_start, branch_id, ingredient_id` | Monday `week_start`, `purchased_qty`, recipe-derived `used_qty`, `wasted_qty`, recorded `unit_cost` |
| `calendar` | One calendar date · `date` | `weekday_num`, English `weekday`, numeric `month`, `is_weekend` |

## Analytics views

| View | Grain | Fields |
|---|---|---|
| `v_sales_lines` | Order line | `date`, `hour` (11–21), `weekday_num`, `weekday`, `month`, `branch`, `order_id`, `product`, `category`, `quantity`, net `revenue`, `food_cost`, `other_cost` |
| `v_hourly` | Branch, date and hour | `branch`, `date`, `hour`, `revenue`, distinct `orders`, `food_cost`, `other_cost`, `labour_hours`, `labour_cost`, allocated `waste_cost`, `contribution` |

Inventory includes weeks beginning 2024-12-30 through 2025-12-29 using only 2025 sales. Purchases equal usage plus waste. Hourly waste allocation preserves the total for each branch and week. The Tableau hourly export appends weekday fields from the calendar.

The load manifest stores a hash of the source CSVs. `docs/schedules.csv` records one paid hour per employee, branch, date and roster, with the assigned role and Monday week start. `forecast_metrics.csv` records July–September validation scores for both models and October–December test scores for the selected model. Tableau's `forecast_vs_actual.csv` is at branch–date–hour grain. The unselected model's columns are blank. `roster_comparison.csv` is at branch–week–roster grain. A missing optimized cost or coverage metric means there is no solved schedule for that row.
