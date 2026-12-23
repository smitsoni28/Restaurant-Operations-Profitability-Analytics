CREATE SCHEMA restaurant;
SET search_path = restaurant, public;

CREATE TABLE load_manifest (
    singleton boolean PRIMARY KEY CHECK (singleton),
    data_hash text NOT NULL CHECK (length(data_hash) = 64)
);
CREATE TABLE branches (
    branch_id text PRIMARY KEY CHECK (branch_id IN ('A', 'B', 'C'))
);
CREATE TABLE products (
    product_id integer PRIMARY KEY CHECK (product_id > 0),
    product text NOT NULL UNIQUE CHECK (product <> ''),
    category text NOT NULL CHECK (category IN ('Burgers', 'Wraps', 'Meals', 'Fries', 'Drinks')),
    unit_price numeric(10,2) NOT NULL CHECK (unit_price > 0),
    unit_cost numeric(14,6) NOT NULL CHECK (unit_cost > 0 AND unit_cost < unit_price)
);
CREATE TABLE ingredients (
    ingredient_id integer PRIMARY KEY CHECK (ingredient_id > 0),
    ingredient text NOT NULL UNIQUE CHECK (ingredient <> ''),
    unit_cost numeric(14,6) NOT NULL CHECK (unit_cost > 0),
    perishable boolean NOT NULL
);
CREATE TABLE recipes (
    product_id integer NOT NULL REFERENCES products,
    ingredient_id integer NOT NULL REFERENCES ingredients,
    quantity numeric(16,6) NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (product_id, ingredient_id)
);
CREATE TABLE employees (
    employee_id integer PRIMARY KEY CHECK (employee_id > 0),
    branch_id text NOT NULL REFERENCES branches,
    role text NOT NULL CHECK (role IN ('Manager', 'Cook', 'Cashier')),
    hourly_rate numeric(14,2) NOT NULL CHECK (hourly_rate >= 13.90),
    weekly_max integer NOT NULL CHECK (weekly_max > 0),
    UNIQUE (employee_id, branch_id)
);
CREATE TABLE employee_skills (
    employee_id integer NOT NULL REFERENCES employees,
    role text NOT NULL CHECK (role IN ('Cook', 'Cashier')),
    PRIMARY KEY (employee_id, role)
);
CREATE TABLE availability (
    employee_id integer NOT NULL REFERENCES employees,
    weekday_num integer NOT NULL CHECK (weekday_num BETWEEN 1 AND 7),
    start_hour integer NOT NULL CHECK (start_hour >= 11),
    end_hour integer NOT NULL CHECK (end_hour <= 22 AND end_hour > start_hour),
    PRIMARY KEY (employee_id, weekday_num)
);
CREATE TABLE calendar (
    date date PRIMARY KEY CHECK (date >= DATE '2025-01-01' AND date < DATE '2026-01-01'),
    weekday_num integer NOT NULL CHECK (weekday_num = EXTRACT(ISODOW FROM date)),
    weekday text NOT NULL CHECK (weekday = TO_CHAR(date, 'FMDay')),
    month integer NOT NULL CHECK (month = EXTRACT(MONTH FROM date)),
    is_weekend boolean NOT NULL CHECK (is_weekend = (weekday_num >= 5))
);
CREATE TABLE shifts (
    employee_id integer NOT NULL,
    branch_id text NOT NULL REFERENCES branches,
    start_ts timestamp NOT NULL,
    end_ts timestamp NOT NULL,
    role text NOT NULL CHECK (role IN ('Cook', 'Cashier')),
    PRIMARY KEY (employee_id, start_ts),
    FOREIGN KEY (employee_id, branch_id) REFERENCES employees (employee_id, branch_id),
    FOREIGN KEY (employee_id, role) REFERENCES employee_skills,
    CHECK (start_ts::date = end_ts::date AND start_ts::date BETWEEN DATE '2025-01-01' AND DATE '2025-12-31'),
    CHECK (start_ts::time >= TIME '11:00' AND end_ts::time <= TIME '22:00'),
    CHECK (date_trunc('hour', start_ts) = start_ts AND date_trunc('hour', end_ts) = end_ts),
    CHECK (end_ts - start_ts BETWEEN INTERVAL '3 hours' AND INTERVAL '6 hours')
);
CREATE UNIQUE INDEX shifts_once_daily ON shifts (employee_id, (start_ts::date));
CREATE TABLE orders (
    order_id integer PRIMARY KEY CHECK (order_id > 0),
    order_ts timestamp NOT NULL CHECK (order_ts::time >= TIME '11:00' AND order_ts::time < TIME '22:00'
        AND order_ts::date BETWEEN DATE '2025-01-01' AND DATE '2025-12-31'),
    branch_id text NOT NULL REFERENCES branches
);
CREATE TABLE order_items (
    order_id integer NOT NULL REFERENCES orders,
    line_no integer NOT NULL CHECK (line_no BETWEEN 1 AND 5),
    product_id integer NOT NULL REFERENCES products,
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price numeric(10,2) NOT NULL CHECK (unit_price > 0),
    unit_cost numeric(14,6) NOT NULL CHECK (unit_cost >= 0),
    discount numeric(12,2) NOT NULL CHECK (discount BETWEEN 0 AND quantity * unit_price),
    other_cost numeric(14,4) NOT NULL CHECK (other_cost = .13 * (quantity * unit_price - discount)),
    PRIMARY KEY (order_id, line_no)
);
CREATE TABLE inventory (
    week_start date NOT NULL CHECK (EXTRACT(ISODOW FROM week_start) = 1
        AND week_start BETWEEN DATE '2024-12-30' AND DATE '2025-12-29'),
    branch_id text NOT NULL REFERENCES branches,
    ingredient_id integer NOT NULL REFERENCES ingredients,
    purchased_qty numeric(18,6) NOT NULL CHECK (purchased_qty = used_qty + wasted_qty),
    used_qty numeric(18,6) NOT NULL CHECK (used_qty >= 0),
    wasted_qty numeric(18,6) NOT NULL CHECK (wasted_qty >= 0),
    unit_cost numeric(14,6) NOT NULL CHECK (unit_cost > 0),
    PRIMARY KEY (week_start, branch_id, ingredient_id)
);
