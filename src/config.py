import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DSN = os.getenv("DATABASE_URL") or "host=127.0.0.1 port=5433 dbname=bi user=bi password=bi"
SEED, YEAR, ORDER_COUNT = 42, 2025, 100_000
BRANCHES = ("A", "B", "C")
BRANCH_SHARE = (.39, .34, .27)
EMPLOYEE_COUNTS = (15, 13, 12)
SERVICE_ROLES = ("Cook", "Cashier")
ROLE_WAGES = {"Cook": 16.00, "Cashier": 13.90, "Manager": 19.00}
WEEKLY_MAX = 36
WEEKLY_BUDGET = dict.fromkeys(BRANCHES, 5_000)
OPEN, CLOSE = 11, 22
SHIFT_MIN, SHIFT_MAX = 3, 6
COOK_ITEMS_PER_HOUR, CASHIER_ORDERS_PER_HOUR = 20, 12
SOLVER_DETERMINISTIC_LIMIT = .35
TEST_START = f"{YEAR}-10-01"
WEEKEND_DEMAND = 1.3
MONTH_WEIGHTS = (.84, .88, 1, 1, 1, 1.12, 1.20, 1.18, 1, 1, 1, 1.18)
HOUR_WEIGHTS = (3, 12, 11, 6, 4, 5, 7, 14, 16, 14, 8)
LINE_WEIGHTS = (.12, .23, .42, .19, .04)
QUANTITY_WEIGHTS = (.65, .30, .05)
DISCOUNT_CHANCE, DISCOUNT_RANGE = .10, (.20, .40)
PACKAGING_SHARE, FEES_SHARE = .05, .08
CATEGORIES = ("Burgers", "Wraps", "Meals", "Fries", "Drinks")
CATEGORY_PRICE = (8.00, 7.50, 12.00, 3.80, 3.00)
CATEGORY_COST_SHARE = (.35, .28, .40, .14, .18)
CATEGORY_SALES_SHARE = (.20, .14, .16, .24, .26)
ITEM_PRICE_FACTOR = (1.10, .91, .96, .99, 1.02, 1.02)
ITEM_COST_FACTOR = (1.10, 1.06, 1.02, .98, .94, .90)
ITEM_SALES_SHARE = (.30, .20, .16, .14, .11, .09)
PRODUCTS = (
    ("Double Beef", "Classic Beef", "Cheese", "Mushroom", "BBQ Beef", "Garden"),
    ("Chicken Caesar", "Grilled Chicken", "Falafel", "Roasted Veg", "BBQ Chicken", "Spiced Beef"),
    ("Steak Plate", "Chicken Plate", "Rice Bowl", "Falafel Bowl", "Veggie Plate", "BBQ Plate"),
    ("Loaded Fries", "Classic Fries", "Garlic Fries", "Paprika Fries", "Herb Fries", "Sweet Potato Fries"),
    ("Fresh Juice", "Cola", "Lemonade", "Iced Tea", "Orange Soda", "Sparkling Water"),
)
# Recipe pools keep the shared ingredients plausible for each product category.
INGREDIENTS = (
    ("Beef", 8, True), ("Chicken", 6, True), ("Bun", 2, True),
    ("Cheese", 5, True), ("Lettuce", 3, True), ("Tomato", 3, True),
    ("Mushroom", 4, True), ("Veg Patty", 5, True), ("Tortilla", 2, True),
    ("Falafel", 4, True), ("Cooked Rice", 2, True), ("Potato", 2, True),
    ("Sweet Potato", 3, True), ("Lemon", 3, True), ("Orange", 3, True),
    ("Chilled Beverage Base", 2, True), ("Prepared Tea", 2, True),
    ("Sauce", 4, False), ("Seasoning", 5, False), ("Sugar", 2, False),
)
PRIMARY = ((0, 0, 0, 6, 0, 7), (1, 1, 9, 5, 1, 0),
           (0, 1, 10, 9, 5, 0), (11, 11, 11, 11, 11, 12), (14, 15, 13, 16, 14, 15))
SIDES = ((2, 3, 4, 5), (8, 3, 4, 5), (10, 4, 5, 11), (3, 13, 11, 12), (15, 13, 14, 16))
PANTRY = (17, 17, 17, 18, 19)
PANTRY_WEIGHT = .035
WASTE_PERISHABLE = (.06, .12, 5, 1.2)
WASTE_OTHER = (.01, .03)
