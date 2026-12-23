from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from src import config as c


def menu(rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    products, recipes = [], []
    for group, category in enumerate(c.CATEGORIES):
        for item, name in enumerate(c.PRODUCTS[group]):
            product = len(products) + 1
            price = round(c.CATEGORY_PRICE[group] * c.ITEM_PRICE_FACTOR[item], 2)
            target = price * c.CATEGORY_COST_SHARE[group] * c.ITEM_COST_FACTOR[item]
            primary = c.PRIMARY[group][item]
            sides = [i for i in c.SIDES[group] if i != primary]
            ingredients = [primary, *rng.choice(sides, size=1 + item % 2, replace=False)]
            weights = rng.uniform(.7, 1.3, len(ingredients))
            weights[0] *= 2
            weights /= weights.sum()
            if item % 3 != 0:
                ingredients.append(c.PANTRY[group])
                weights = np.append(weights * (1 - c.PANTRY_WEIGHT), c.PANTRY_WEIGHT)
            cost = 0.0
            for ingredient, weight in zip(ingredients, weights):
                unit_cost = c.INGREDIENTS[ingredient][1]
                amount = round(float(target * weight / unit_cost), 6)
                recipes.append((product, ingredient + 1, amount))
                cost += unit_cost * amount
            products.append((product, f"{name} {category}", category, price, round(cost, 6)))
    ingredients = [(i, *row) for i, row in enumerate(c.INGREDIENTS, 1)]
    return (pd.DataFrame(products, columns="product_id product category unit_price unit_cost".split()),
            pd.DataFrame(recipes, columns="product_id ingredient_id quantity".split()),
            pd.DataFrame(ingredients, columns="ingredient_id ingredient unit_cost perishable".split()))


def staffing(days: pd.DatetimeIndex) -> dict[str, pd.DataFrame]:
    employees, skills, availability, shifts = [], [], [], []
    for branch, count in zip(c.BRANCHES, c.EMPLOYEE_COUNTS):
        crew = {}
        for i in range(count):
            employee = len(employees) + 1
            home = "Manager" if i == count - 1 else c.SERVICE_ROLES[i % 2]
            trained = c.SERVICE_ROLES if home == "Manager" or i < 2 else (home,)
            off = i % 7 + 1
            crew[employee] = (home, trained, off)
            employees.append((employee, branch, home, c.ROLE_WAGES[home], c.WEEKLY_MAX))
            skills.extend((employee, role) for role in trained)
            availability.extend((employee, day, c.OPEN, c.CLOSE) for day in range(1, 8) if day != off)
        used = dict.fromkeys(crew, 0)
        template = {}
        for day in range(1, 8):
            # Cover opening and closing, plus fixed meal and weekend relief.
            blocks = [(role, start, end) for role in c.SERVICE_ROLES for start, end in ((11, 16), (16, 22))]
            blocks += [("Cook", 11, 15), ("Cook", 17, 22)]
            if day >= 5:
                blocks += [("Cook", 17, 22), ("Cashier", 17, 22)]
            assigned = set()
            template[day] = []
            for role, start, end in blocks:
                candidates = [e for e, (_, trained, off) in crew.items()
                              if role in trained and day != off and e not in assigned
                              and used[e] + end - start <= c.WEEKLY_MAX]
                employee = min(candidates, key=lambda e: (crew[e][0] != role, used[e], e))
                assigned.add(employee)
                used[employee] += end - start
                template[day].append((employee, role, start, end))
        for day in days:
            for employee, role, start, end in template[day.isoweekday()]:
                shifts.append((employee, branch, day + pd.Timedelta(hours=start),
                               day + pd.Timedelta(hours=end), role))
    return {name: pd.DataFrame(rows, columns=columns.split()) for name, rows, columns in (
        ("employees", employees, "employee_id branch_id role hourly_rate weekly_max"),
        ("employee_skills", skills, "employee_id role"),
        ("availability", availability, "employee_id weekday_num start_hour end_hour"),
        ("shifts", shifts, "employee_id branch_id start_ts end_ts role"),
    )}


def generate(directory: Path = c.ROOT / "data", seed: int = c.SEED) -> None:
    rng = np.random.default_rng(seed)
    directory.mkdir(parents=True, exist_ok=True)
    days = pd.date_range(date(c.YEAR, 1, 1), date(c.YEAR, 12, 31))
    weekend = days.day_of_week >= 4
    calendar = pd.DataFrame({"date": days, "weekday_num": days.day_of_week + 1,
                             "weekday": days.day_name(), "month": days.month, "is_weekend": weekend})
    products, recipes, ingredients = menu(rng)
    weights = np.array(c.MONTH_WEIGHTS)[days.month - 1] * np.where(weekend, c.WEEKEND_DEMAND, 1)
    day = days[rng.choice(len(days), c.ORDER_COUNT, p=weights / weights.sum())]
    hour_weights = np.array(c.HOUR_WEIGHTS)
    hours = rng.choice(np.arange(c.OPEN, c.CLOSE), c.ORDER_COUNT, p=hour_weights / hour_weights.sum())
    timestamp = day + pd.to_timedelta(hours * 3600 + rng.integers(0, 3600, c.ORDER_COUNT), unit="s")
    orders = pd.DataFrame({"order_ts": timestamp,
                           "branch_id": rng.choice(c.BRANCHES, c.ORDER_COUNT, p=c.BRANCH_SHARE)})
    orders = orders.sort_values("order_ts", kind="stable", ignore_index=True)
    orders.insert(0, "order_id", np.arange(1, c.ORDER_COUNT + 1))
    counts = rng.choice(np.arange(1, 6), c.ORDER_COUNT, p=c.LINE_WEIGHTS)
    sales_mix = np.outer(c.CATEGORY_SALES_SHARE, c.ITEM_SALES_SHARE).ravel()
    product = rng.choice(len(products), counts.sum(), p=sales_mix)
    quantity = rng.choice(np.arange(1, 4), counts.sum(), p=c.QUANTITY_WEIGHTS)
    price, cost = (products[column].to_numpy()[product] for column in ("unit_price", "unit_cost"))
    gross = quantity * price
    discount = (gross * rng.uniform(*c.DISCOUNT_RANGE, len(product))
                * (rng.random(len(product)) < c.DISCOUNT_CHANCE)).round(2)
    revenue = gross - discount
    items = pd.DataFrame({"order_id": np.repeat(orders.order_id, counts),
                          "line_no": np.arange(counts.sum()) - np.repeat(counts.cumsum() - counts, counts) + 1,
                          "product_id": product + 1, "quantity": quantity, "unit_price": price,
                          "unit_cost": cost, "discount": discount,
                          "other_cost": (revenue * (c.PACKAGING_SHARE + c.FEES_SHARE)).round(4)})
    roster = staffing(days)
    inventory = stock(orders, items, recipes, ingredients, days, rng)
    branches = pd.DataFrame({"branch_id": c.BRANCHES})
    tables = dict(branches=branches, products=products, ingredients=ingredients, recipes=recipes,
                  orders=orders, order_items=items, inventory=inventory, calendar=calendar, **roster)
    for name, frame in tables.items():
        frame.to_csv(directory / f"{name}.csv", index=False)


def stock(orders: pd.DataFrame, items: pd.DataFrame, recipes: pd.DataFrame,
          ingredients: pd.DataFrame, days: pd.DatetimeIndex, rng: np.random.Generator) -> pd.DataFrame:
    weeks = days.to_period("W-SUN").start_time.unique()
    sales = items[["order_id", "product_id", "quantity"]].merge(orders, on="order_id")
    sales["week_start"] = sales.order_ts.dt.to_period("W-SUN").dt.start_time
    units = sales.groupby(["week_start", "branch_id", "product_id"], as_index=False).quantity.sum()
    usage = units.merge(recipes.rename(columns={"quantity": "recipe_qty"}), on="product_id")
    usage["used_qty"] = usage.quantity * usage.recipe_qty
    keys = ["week_start", "branch_id", "ingredient_id"]
    grid = pd.MultiIndex.from_product([weeks, c.BRANCHES, ingredients.ingredient_id], names=keys)
    inventory = usage.groupby(keys).used_qty.sum().reindex(grid, fill_value=0).round(6).reset_index()
    inventory = inventory.merge(ingredients, on="ingredient_id")
    minimum, maximum, a, b = c.WASTE_PERISHABLE
    rates = np.where(inventory.perishable, minimum + (maximum - minimum) * rng.beta(a, b, len(grid)),
                     rng.uniform(*c.WASTE_OTHER, len(grid)))
    inventory["wasted_qty"] = (inventory.used_qty * rates).round(6)
    inventory["purchased_qty"] = (inventory.used_qty + inventory.wasted_qty).round(6)
    return inventory[[*keys, "purchased_qty", "used_qty", "wasted_qty", "unit_cost"]]
