CREATE VIEW v_sales_lines AS
SELECT c.date, EXTRACT(HOUR FROM o.order_ts)::int AS hour, c.weekday_num, c.weekday, c.month,
       o.branch_id AS branch, o.order_id, p.product, p.category, i.quantity,
       i.quantity * i.unit_price - i.discount AS revenue,
       i.quantity * i.unit_cost AS food_cost, i.other_cost
FROM order_items i
JOIN orders o USING (order_id)
JOIN products p USING (product_id)
JOIN calendar c ON c.date = o.order_ts::date;

CREATE VIEW v_hourly AS
WITH sales AS (
    SELECT branch, date, hour, SUM(revenue) AS revenue, COUNT(DISTINCT order_id) AS orders,
           SUM(food_cost) AS food_cost, SUM(other_cost) AS other_cost
    FROM v_sales_lines
    GROUP BY branch, date, hour
), labour AS (
    SELECT s.branch_id AS branch, t.slot::date AS date, EXTRACT(HOUR FROM t.slot)::int AS hour,
           COUNT(*) AS labour_hours, SUM(e.hourly_rate) AS labour_cost
    FROM shifts s
    JOIN employees e USING (employee_id, branch_id)
    CROSS JOIN LATERAL generate_series(s.start_ts, s.end_ts - INTERVAL '1 hour', INTERVAL '1 hour') t(slot)
    GROUP BY s.branch_id, t.slot::date, EXTRACT(HOUR FROM t.slot)
), hours AS (
    -- Join after aggregation so sales never multiply staffing rows.
    SELECT branch, date, hour, COALESCE(revenue, 0) AS revenue, COALESCE(orders, 0) AS orders,
           COALESCE(food_cost, 0) AS food_cost, COALESCE(other_cost, 0) AS other_cost,
           COALESCE(labour_hours, 0) AS labour_hours, COALESCE(labour_cost, 0) AS labour_cost,
           date_trunc('week', date::timestamp)::date AS week_start
    FROM sales FULL JOIN labour USING (branch, date, hour)
    WHERE date >= DATE '2025-01-01' AND date < DATE '2026-01-01'
), waste AS (
    SELECT branch_id AS branch, week_start, SUM(wasted_qty * unit_cost) AS cost
    FROM inventory GROUP BY branch_id, week_start
), allocated AS (
    -- The denominator includes only modeled dates, including partial boundary weeks.
    SELECT h.*, COALESCE(w.cost, 0) * COALESCE(
           revenue / NULLIF(SUM(revenue) OVER week, 0), 1.0 / COUNT(*) OVER week) AS waste_cost
    FROM hours h LEFT JOIN waste w USING (branch, week_start)
    WINDOW week AS (PARTITION BY branch, week_start)
)
SELECT branch, date, hour, revenue, orders, food_cost, other_cost, labour_hours, labour_cost, waste_cost,
       revenue - food_cost - other_cost - labour_cost - waste_cost AS contribution
FROM allocated;
