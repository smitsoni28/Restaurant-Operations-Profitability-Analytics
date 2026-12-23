-- Q01: Contribution ranking by branch
-- Rank sites by annual contribution after food, other costs, labour and waste.
WITH totals AS (
    SELECT branch, SUM(revenue) AS revenue, SUM(contribution) AS contribution
    FROM v_hourly GROUP BY branch
)
SELECT RANK() OVER (ORDER BY contribution DESC) AS contribution_rank, *,
       contribution / NULLIF(revenue, 0) AS contribution_margin
FROM totals ORDER BY contribution_rank, branch;

-- Q02: KPI scorecard by branch
-- Compare operating scale, cost mix and productivity on a common basis.
SELECT branch, SUM(revenue) AS revenue, SUM(orders) AS orders,
       SUM(revenue) / NULLIF(SUM(orders), 0) AS avg_order_value,
       SUM(food_cost) AS food_cost, SUM(food_cost) / NULLIF(SUM(revenue), 0) AS food_pct,
       SUM(other_cost) AS other_cost, SUM(labour_hours) AS labour_hours,
       SUM(labour_cost) AS labour_cost, SUM(labour_cost) / NULLIF(SUM(revenue), 0) AS labour_pct,
       SUM(revenue) / NULLIF(SUM(labour_hours), 0) AS sales_per_labour_hour,
       SUM(waste_cost) AS waste_cost, SUM(contribution) AS contribution,
       SUM(contribution) / NULLIF(SUM(revenue), 0) AS contribution_margin
FROM v_hourly GROUP BY branch ORDER BY branch;

-- Q03: Monthly revenue and month-over-month change
-- Identify acceleration and slowdowns across all sites.
WITH monthly AS (
    SELECT EXTRACT(MONTH FROM date)::int AS month, SUM(revenue) AS revenue
    FROM v_hourly GROUP BY 1
), prior AS (
    SELECT *, LAG(revenue) OVER (ORDER BY month) AS previous_revenue FROM monthly
)
SELECT *, (revenue - previous_revenue) / NULLIF(previous_revenue, 0) AS mom_pct
FROM prior ORDER BY month;

-- Q04: Three-month rolling revenue
-- Smooth seasonal noise using trailing revenue, retaining partial startup windows.
WITH monthly AS (
    SELECT EXTRACT(MONTH FROM date)::int AS month, SUM(revenue) AS revenue
    FROM v_hourly GROUP BY 1
)
SELECT *, SUM(revenue) OVER monthly_window AS rolling_3_month_revenue,
       COUNT(*) OVER monthly_window AS months_in_window
FROM monthly WINDOW monthly_window AS (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
ORDER BY month;

-- Q05: High-revenue low-margin products
-- Identify items above median product revenue but below the sales-weighted menu margin.
WITH products AS (
    SELECT product, category, SUM(revenue) AS revenue,
           SUM(revenue - food_cost - other_cost) AS margin_eur
    FROM v_sales_lines GROUP BY product, category
), benchmarks AS (
    SELECT PERCENTILE_CONT(.5) WITHIN GROUP (ORDER BY revenue) AS median_revenue,
           SUM(margin_eur) / NULLIF(SUM(revenue), 0) AS menu_margin FROM products
)
SELECT product, category, revenue, margin_eur / NULLIF(revenue, 0) AS product_margin, menu_margin
FROM products CROSS JOIN benchmarks
WHERE revenue > median_revenue AND margin_eur / NULLIF(revenue, 0) < menu_margin
ORDER BY revenue DESC, product;

-- Q06: Product rank within category
-- Show the revenue leaders within each product family.
WITH totals AS (
    SELECT category, product, SUM(quantity) AS units, SUM(revenue) AS revenue
    FROM v_sales_lines GROUP BY category, product
)
SELECT *, RANK() OVER (PARTITION BY category ORDER BY revenue DESC) AS category_rank
FROM totals ORDER BY category, category_rank, product;

-- Q07: Menu matrix
-- Classify items by unit popularity and margin relative to menu benchmarks.
WITH totals AS (
    SELECT product, category, SUM(quantity) AS units, SUM(revenue) AS revenue,
           SUM(revenue - food_cost - other_cost) AS margin_eur
    FROM v_sales_lines GROUP BY product, category
), benchmarks AS (
    SELECT PERCENTILE_CONT(.5) WITHIN GROUP (ORDER BY units) AS median_units,
           SUM(margin_eur) / NULLIF(SUM(revenue), 0) AS menu_margin FROM totals
), flags AS (
    SELECT *, units >= median_units AS high_popularity,
           margin_eur / NULLIF(revenue, 0) >= menu_margin AS high_margin
    FROM totals CROSS JOIN benchmarks
)
SELECT product, category, units, margin_eur / NULLIF(revenue, 0) AS product_margin,
       high_popularity, high_margin,
       CASE WHEN high_popularity AND high_margin THEN 'Star'
            WHEN high_popularity THEN 'Plowhorse'
            WHEN high_margin THEN 'Puzzle' ELSE 'Dog' END AS quadrant
FROM flags ORDER BY units DESC, product;

-- Q08: Pareto revenue share
-- Reveal how much of total sales the highest-revenue products account for.
WITH totals AS (
    SELECT product, SUM(revenue) AS revenue FROM v_sales_lines GROUP BY product
)
SELECT product, revenue, ROW_NUMBER() OVER ranked AS revenue_rank,
       revenue / NULLIF(SUM(revenue) OVER (), 0) AS revenue_share,
       SUM(revenue) OVER ranked / NULLIF(SUM(revenue) OVER (), 0) AS cumulative_share
FROM totals WINDOW ranked AS (ORDER BY revenue DESC, product ROWS UNBOUNDED PRECEDING)
ORDER BY revenue_rank;

-- Q09: Sales by hour
-- Locate the strongest and weakest sales hours for each branch.
SELECT branch, hour, SUM(revenue) AS revenue, SUM(orders) AS orders,
       AVG(revenue) AS avg_slot_revenue
FROM v_hourly GROUP BY branch, hour ORDER BY branch, hour;

-- Q10: Weekday by hour demand
-- Compare typical order load for recurring weekday and hour slots.
SELECT h.branch, c.weekday_num, c.weekday, h.hour,
       AVG(h.orders) AS avg_orders, AVG(h.revenue) AS avg_revenue
FROM v_hourly h JOIN calendar c USING (date)
GROUP BY h.branch, c.weekday_num, c.weekday, h.hour ORDER BY h.branch, c.weekday_num, h.hour;

-- Q11: Weekday versus weekend
-- Compare demand per trading day for day groups and find the quietest individual day.
WITH daily AS (
    SELECT date, SUM(revenue) AS revenue, SUM(orders) AS orders,
           SUM(revenue - food_cost - other_cost) AS margin_eur
    FROM v_hourly GROUP BY date
)
SELECT CASE WHEN c.is_weekend THEN 'Weekend' ELSE 'Weekday' END AS day_group,
       c.weekday_num, c.weekday, COUNT(*) AS trading_days, SUM(revenue) AS revenue,
       AVG(revenue) AS avg_daily_revenue, AVG(orders) AS avg_daily_orders,
       SUM(margin_eur) / NULLIF(SUM(revenue), 0) AS sales_margin
FROM daily JOIN calendar c USING (date)
GROUP BY GROUPING SETS ((c.is_weekend), (c.is_weekend, c.weekday_num, c.weekday))
ORDER BY c.is_weekend, c.weekday_num NULLS FIRST;

-- Q12: Overstaffed slots
-- Flag recurring slots whose sales per labour hour fall below 60% of their branch median.
WITH slots AS (
    SELECT h.branch, c.weekday_num, c.weekday, h.hour, COUNT(*) AS occurrences,
           MIN(h.labour_hours) AS min_staff, SUM(h.revenue) AS revenue,
           SUM(h.revenue) / NULLIF(SUM(h.labour_hours), 0) AS sales_per_labour_hour,
           SUM(h.labour_cost) / NULLIF(SUM(h.labour_hours), 0) AS avg_hourly_rate
    FROM v_hourly h JOIN calendar c USING (date)
    GROUP BY h.branch, c.weekday_num, c.weekday, h.hour HAVING SUM(h.labour_hours) > 0
), baseline AS (
    SELECT branch, PERCENTILE_CONT(.5) WITHIN GROUP (ORDER BY sales_per_labour_hour) AS branch_median
    FROM slots GROUP BY branch
)
SELECT s.*, b.branch_median, s.sales_per_labour_hour / NULLIF(b.branch_median, 0) AS median_ratio
FROM slots s JOIN baseline b USING (branch)
WHERE s.sales_per_labour_hour < .60 * b.branch_median
ORDER BY median_ratio, branch, weekday_num, hour;

-- Q13: Understaffed slots
-- Flag recurring slots whose sales per labour hour exceed 150% of their branch median.
WITH slots AS (
    SELECT h.branch, c.weekday_num, c.weekday, h.hour,
           SUM(h.revenue) / NULLIF(SUM(h.labour_hours), 0) AS sales_per_labour_hour
    FROM v_hourly h JOIN calendar c USING (date)
    GROUP BY h.branch, c.weekday_num, c.weekday, h.hour HAVING SUM(h.labour_hours) > 0
), baseline AS (
    SELECT branch, PERCENTILE_CONT(.5) WITHIN GROUP (ORDER BY sales_per_labour_hour) AS branch_median
    FROM slots GROUP BY branch
)
SELECT s.*, b.branch_median, s.sales_per_labour_hour / NULLIF(b.branch_median, 0) AS median_ratio
FROM slots s JOIN baseline b USING (branch)
WHERE s.sales_per_labour_hour > 1.50 * b.branch_median
ORDER BY median_ratio DESC, branch, weekday_num, hour;

-- Q14: Labour percentage by branch and month
-- Track how much of each month's sales each branch spends on scheduled hours.
SELECT branch, EXTRACT(MONTH FROM date)::int AS month, SUM(revenue) AS revenue,
       SUM(labour_cost) AS labour_cost, SUM(labour_hours) AS labour_hours,
       SUM(labour_cost) / NULLIF(SUM(revenue), 0) AS labour_pct
FROM v_hourly GROUP BY branch, 2 ORDER BY branch, month;

-- Q15: Labour effect on contribution
-- Compare contribution across quartiles of branch-day labour share.
WITH daily AS (
    SELECT branch, date, SUM(revenue) AS revenue, SUM(labour_cost) AS labour_cost,
           SUM(contribution) AS contribution
    FROM v_hourly GROUP BY branch, date HAVING SUM(revenue) > 0
), buckets AS (
    SELECT *, NTILE(4) OVER (ORDER BY labour_cost / revenue, branch, date) AS labour_pct_quartile
    FROM daily
)
SELECT labour_pct_quartile, COUNT(*) AS branch_days, SUM(revenue) AS revenue,
       SUM(labour_cost) / SUM(revenue) AS labour_pct, AVG(contribution) AS avg_daily_contribution,
       SUM(contribution) AS contribution, SUM(contribution) / SUM(revenue) AS contribution_margin
FROM buckets GROUP BY labour_pct_quartile ORDER BY labour_pct_quartile;

-- Q16: Top waste ingredients
-- Prioritize ingredients with the greatest annual spoilage cost.
WITH totals AS (
    SELECT i.ingredient, SUM(n.wasted_qty) AS wasted_qty, SUM(n.wasted_qty * n.unit_cost) AS waste_cost
    FROM inventory n JOIN ingredients i USING (ingredient_id) GROUP BY i.ingredient
)
SELECT *, RANK() OVER (ORDER BY waste_cost DESC) AS waste_rank,
       waste_cost / NULLIF(SUM(waste_cost) OVER (), 0) AS waste_share
FROM totals ORDER BY waste_rank, ingredient;

-- Q17: Waste by branch and month
-- Compare waste trends using the same date allocation as contribution.
SELECT branch, EXTRACT(MONTH FROM date)::int AS month, SUM(waste_cost) AS waste_cost,
       SUM(waste_cost) / NULLIF(SUM(revenue), 0) AS waste_pct
FROM v_hourly GROUP BY branch, 2 ORDER BY branch, month;

-- Q18: Price candidates
-- Test a five-percent net price increase for popular, below-average margin items.
WITH totals AS (
    SELECT product, category, SUM(quantity) AS units, SUM(revenue) AS revenue,
           SUM(food_cost) AS food_cost, SUM(other_cost) AS other_cost
    FROM v_sales_lines GROUP BY product, category
), benchmarks AS (
    SELECT PERCENTILE_CONT(.5) WITHIN GROUP (ORDER BY units) AS median_units,
           SUM(revenue - food_cost - other_cost) / NULLIF(SUM(revenue), 0) AS menu_margin
    FROM totals
)
SELECT product, category, units, revenue, menu_margin,
       (revenue - food_cost - other_cost) / NULLIF(revenue, 0) AS product_margin,
       .05 * (revenue - other_cost) AS gain_flat_volume,
       .95 * (1.05 * (revenue - other_cost) - food_cost)
           - (revenue - food_cost - other_cost) AS gain_volume_down_5pct
FROM totals CROSS JOIN benchmarks
WHERE units > median_units AND (revenue - food_cost - other_cost) / NULLIF(revenue, 0) < menu_margin
ORDER BY gain_flat_volume DESC, product;

-- Q19: Discount impact by branch
-- Quantify gross sales given up and the share of orders receiving a discount.
SELECT o.branch_id AS branch, SUM(i.quantity * i.unit_price) AS gross_revenue,
       SUM(i.discount) AS discounts, SUM(i.quantity * i.unit_price - i.discount) AS revenue,
       SUM(i.discount) / NULLIF(SUM(i.quantity * i.unit_price), 0) AS discount_pct,
       COUNT(DISTINCT o.order_id) FILTER (WHERE i.discount > 0)::numeric
           / NULLIF(COUNT(DISTINCT o.order_id), 0) AS discounted_order_share
FROM order_items i JOIN orders o USING (order_id) GROUP BY o.branch_id ORDER BY branch;

-- Q20: Average order value and basket size by daypart
-- Identify dayparts with stronger transaction values and more units per order.
WITH parts AS (
    SELECT *, CASE WHEN hour < 14 THEN 'Lunch' WHEN hour < 18 THEN 'Afternoon' ELSE 'Dinner' END AS daypart
    FROM v_sales_lines
)
SELECT daypart, COUNT(DISTINCT order_id) AS orders,
       SUM(revenue) / NULLIF(COUNT(DISTINCT order_id), 0) AS avg_order_value,
       SUM(quantity)::numeric / NULLIF(COUNT(DISTINCT order_id), 0) AS avg_basket_size
FROM parts GROUP BY daypart ORDER BY MIN(hour);

-- Q21: Best and worst 10 days
-- Surface chain-wide dates with the highest and lowest total contribution.
WITH daily AS (
    SELECT date, SUM(revenue) AS revenue, SUM(contribution) AS contribution FROM v_hourly GROUP BY date
), ranked AS (
    SELECT *, ROW_NUMBER() OVER (ORDER BY contribution DESC, date) AS best_rank,
           ROW_NUMBER() OVER (ORDER BY contribution, date) AS worst_rank FROM daily
)
SELECT CASE WHEN best_rank <= 10 THEN 'Best' ELSE 'Worst' END AS cohort,
       LEAST(best_rank, worst_rank) AS rank, date, revenue, contribution
FROM ranked WHERE best_rank <= 10 OR worst_rank <= 10 ORDER BY cohort, rank;

-- Q22: Employee hours and cost
-- Reconcile each worker's hours and cost for rostering review.
WITH hours AS (
    SELECT employee_id, COUNT(*) AS shifts, SUM(EXTRACT(EPOCH FROM end_ts - start_ts) / 3600) AS hours
    FROM shifts GROUP BY employee_id
)
SELECT e.employee_id, e.branch_id AS branch, e.role, COALESCE(h.shifts, 0) AS shifts,
       COALESCE(h.hours, 0) AS labour_hours, e.hourly_rate,
       COALESCE(h.hours, 0) * e.hourly_rate AS labour_cost
FROM employees e LEFT JOIN hours h USING (employee_id) ORDER BY branch, labour_cost DESC, e.employee_id;
