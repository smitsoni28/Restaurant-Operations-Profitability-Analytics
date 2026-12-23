-- Orphans and orders without lines.
SELECT 'orphan order item' AS issue, i.order_id::text AS key
FROM order_items i LEFT JOIN orders o USING (order_id) LEFT JOIN products p USING (product_id)
WHERE o.order_id IS NULL OR p.product_id IS NULL
UNION ALL
SELECT 'order without lines or missing dimensions', o.order_id::text
FROM orders o LEFT JOIN branches b USING (branch_id) LEFT JOIN calendar c ON c.date = o.order_ts::date
WHERE b.branch_id IS NULL OR c.date IS NULL OR NOT EXISTS (
    SELECT 1 FROM order_items i WHERE i.order_id = o.order_id)
UNION ALL
SELECT 'orphan recipe', r.product_id::text
FROM recipes r LEFT JOIN products p USING (product_id) LEFT JOIN ingredients i USING (ingredient_id)
WHERE p.product_id IS NULL OR i.ingredient_id IS NULL
UNION ALL
SELECT 'orphan inventory', n.ingredient_id::text
FROM inventory n LEFT JOIN branches b USING (branch_id) LEFT JOIN ingredients i USING (ingredient_id)
WHERE b.branch_id IS NULL OR i.ingredient_id IS NULL
UNION ALL
SELECT 'orphan employee', e.employee_id::text
FROM employees e LEFT JOIN branches b USING (branch_id) WHERE b.branch_id IS NULL
UNION ALL
SELECT 'orphan shift', s.employee_id::text
FROM shifts s LEFT JOIN employees e USING (employee_id, branch_id)
LEFT JOIN calendar c ON c.date = s.start_ts::date
WHERE e.employee_id IS NULL OR c.date IS NULL;

-- Negative quantities or charges and excess discounts.
SELECT 'invalid order item' AS issue, order_id::text AS key FROM order_items
WHERE LEAST(quantity, unit_price, unit_cost, discount, other_cost) < 0 OR discount > quantity * unit_price
UNION ALL
SELECT 'invalid inventory', ingredient_id::text FROM inventory
WHERE LEAST(purchased_qty, used_qty, wasted_qty, unit_cost) < 0 OR purchased_qty <> used_qty + wasted_qty
UNION ALL
SELECT 'invalid product', product_id::text FROM products WHERE LEAST(unit_price, unit_cost) < 0
UNION ALL
SELECT 'invalid ingredient', ingredient_id::text FROM ingredients WHERE unit_cost < 0
UNION ALL
SELECT 'invalid recipe', product_id::text FROM recipes WHERE quantity < 0
UNION ALL
SELECT 'invalid rate', employee_id::text FROM employees WHERE hourly_rate < 0;

-- Verify opening hours, whole hours, shift duration and overlaps.
WITH schedule AS (
    SELECT *, LAG(end_ts) OVER (PARTITION BY employee_id ORDER BY start_ts) AS previous_end FROM shifts
)
SELECT 'invalid shift' AS issue, employee_id::text AS key FROM schedule
WHERE start_ts::date <> end_ts::date OR start_ts::time < TIME '11:00' OR end_ts::time > TIME '22:00'
   OR start_ts <> date_trunc('hour', start_ts) OR end_ts <> date_trunc('hour', end_ts)
   OR end_ts - start_ts NOT BETWEEN INTERVAL '3 hours' AND INTERVAL '6 hours' OR start_ts < previous_end;

-- Check the fixed roster against availability, weekly limits and minimum service coverage.
SELECT 'shift outside availability' AS issue, s.employee_id::text AS key
FROM shifts s LEFT JOIN availability a
ON a.employee_id = s.employee_id AND a.weekday_num = EXTRACT(ISODOW FROM s.start_ts)
WHERE a.employee_id IS NULL OR EXTRACT(HOUR FROM s.start_ts) < a.start_hour
    OR EXTRACT(HOUR FROM s.end_ts) > a.end_hour
UNION ALL
SELECT 'weekly employee limit', s.employee_id::text
FROM shifts s JOIN employees e USING (employee_id)
GROUP BY s.employee_id, e.weekly_max, date_trunc('week', start_ts)
HAVING SUM(EXTRACT(EPOCH FROM end_ts - start_ts)) / 3600 > e.weekly_max
UNION ALL
SELECT 'baseline service coverage', b.branch_id
FROM branches b CROSS JOIN calendar c CROSS JOIN generate_series(11, 21) AS h(hour)
WHERE NOT EXISTS (
    SELECT 1 FROM shifts s WHERE s.branch_id = b.branch_id AND s.start_ts <= c.date + make_time(h.hour, 0, 0)
    AND s.end_ts > c.date + make_time(h.hour, 0, 0) GROUP BY s.branch_id HAVING COUNT(DISTINCT s.role) = 2);

-- Check all base grains and the joined hourly grain.
SELECT 'duplicate branch' AS issue, branch_id AS key FROM branches GROUP BY branch_id HAVING COUNT(*) > 1
UNION ALL SELECT 'duplicate product', product_id::text FROM products GROUP BY product_id HAVING COUNT(*) > 1
UNION ALL SELECT 'duplicate ingredient', ingredient_id::text FROM ingredients GROUP BY ingredient_id HAVING COUNT(*) > 1
UNION ALL SELECT 'duplicate recipe', product_id::text FROM recipes GROUP BY product_id, ingredient_id HAVING COUNT(*) > 1
UNION ALL SELECT 'duplicate employee', employee_id::text FROM employees GROUP BY employee_id HAVING COUNT(*) > 1
UNION ALL SELECT 'duplicate shift', employee_id::text FROM shifts GROUP BY employee_id, start_ts HAVING COUNT(*) > 1
UNION ALL SELECT 'duplicate order', order_id::text FROM orders GROUP BY order_id HAVING COUNT(*) > 1
UNION ALL SELECT 'duplicate order line', order_id::text FROM order_items GROUP BY order_id, line_no HAVING COUNT(*) > 1
UNION ALL SELECT 'duplicate inventory', branch_id FROM inventory GROUP BY week_start, branch_id, ingredient_id HAVING COUNT(*) > 1
UNION ALL SELECT 'duplicate date', date::text FROM calendar GROUP BY date HAVING COUNT(*) > 1
UNION ALL SELECT 'duplicate hourly slot', branch FROM v_hourly GROUP BY branch, date, hour HAVING COUNT(*) > 1;

-- Reconcile hourly revenue, labour cost, labour hours and inventory waste with the source.
WITH sales AS (
    SELECT branch_id AS branch, SUM(quantity * unit_price - discount) AS revenue
    FROM order_items JOIN orders USING (order_id) GROUP BY branch_id
), labour AS (
    SELECT branch_id AS branch, SUM(EXTRACT(EPOCH FROM end_ts - start_ts) / 3600) AS hours,
           SUM(EXTRACT(EPOCH FROM end_ts - start_ts) / 3600 * hourly_rate) AS cost
    FROM shifts JOIN employees USING (employee_id, branch_id) GROUP BY branch_id
), waste AS (
    SELECT branch_id AS branch, SUM(wasted_qty * unit_cost) AS cost FROM inventory GROUP BY branch_id
)
SELECT 'hourly reconciliation' AS issue, h.branch AS key
FROM v_hourly h JOIN sales s USING (branch) JOIN labour l USING (branch) JOIN waste w USING (branch)
GROUP BY h.branch, s.revenue, l.hours, l.cost, w.cost
HAVING ABS(SUM(h.revenue) - s.revenue) > .01 OR ABS(SUM(h.labour_hours) - l.hours) > .01
    OR ABS(SUM(h.labour_cost) - l.cost) > .01 OR ABS(SUM(h.waste_cost) - w.cost) > .01;

-- Reconcile recipe cost with the menu and verify each recipe has 2–4 ingredients.
SELECT 'invalid recipe cost or size' AS issue, p.product_id::text AS key
FROM products p LEFT JOIN recipes r USING (product_id) LEFT JOIN ingredients i USING (ingredient_id)
GROUP BY p.product_id, p.unit_cost
HAVING COUNT(i.ingredient_id) NOT BETWEEN 2 AND 4 OR SUM(r.quantity * i.unit_cost) <> p.unit_cost;
