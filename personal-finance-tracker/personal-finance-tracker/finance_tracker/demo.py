"""Made-up demo data so a new user can see the dashboard straight away."""

from datetime import date

from . import services
from .money import parse_amount

# (day of month, category, kind, amount, note)
MONTHLY = [
    (1, "Salary", "income", "85000", "Monthly salary"),
    (2, "Rent", "expense", "22000", "House rent"),
    (4, "Groceries", "expense", "4350", "Supermarket"),
    (7, "Utilities", "expense", "2180", "Electricity and internet"),
    (9, "Transport", "expense", "1500", "Metro card recharge"),
    (12, "Dining Out", "expense", "1840", "Dinner with friends"),
    (15, "Freelance", "income", "12000", "Side project"),
    (18, "Groceries", "expense", "3920", "Vegetables and staples"),
    (21, "Entertainment", "expense", "799", "Streaming subscription"),
    (24, "Shopping", "expense", "2600", "Clothes"),
    (27, "Health", "expense", "950", "Pharmacy"),
]

BUDGETS = {
    "Rent": "22000",
    "Groceries": "9000",
    "Utilities": "2500",
    "Transport": "2000",
    "Dining Out": "1500",
    "Entertainment": "1000",
    "Shopping": "3000",
}


def seed_demo(conn, today: date | None = None) -> int:
    if conn.execute("SELECT 1 FROM transactions LIMIT 1").fetchone():
        raise ValueError("The database already has transactions; nothing was added.")
    today = today or date.today()
    current = today.strftime("%Y-%m")
    count = 0
    with conn:
        for offset in range(-5, 1):
            month = services.shift_month(current, offset)
            for day, category, kind, amount, note in MONTHLY:
                occurred = f"{month}-{day:02d}"
                if occurred > today.isoformat():
                    continue
                minor = parse_amount(amount)
                if kind == "expense" and category not in ("Rent", "Entertainment"):
                    minor = minor * (100 + (offset % 3) * 6) // 100  # small variation
                category_id = services.find_or_create_category(conn, category, kind)
                services.insert_transaction(conn, occurred, minor, category_id, note)
                count += 1
        for category, amount in BUDGETS.items():
            category_id = services.find_or_create_category(conn, category, "expense")
            conn.execute(
                "INSERT OR IGNORE INTO budgets (category_id, month, amount_minor) "
                "VALUES (?, ?, ?)",
                (category_id, current, parse_amount(amount)),
            )
    return count
