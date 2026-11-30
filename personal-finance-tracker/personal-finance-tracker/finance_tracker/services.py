"""Business logic. Every function takes a database connection, so it is easy to test."""

import csv
import io
import re
import sqlite3
from datetime import date

from .money import parse_amount, to_input

KINDS = ("income", "expense")
CSV_COLUMNS = ["date", "type", "category", "amount", "description"]
MAX_NOTE = 200
MAX_NAME = 40
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


# ---------------------------------------------------------------- validation
def parse_date(text: str) -> str:
    text = (text or "").strip()
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        try:
            if 1900 <= date.fromisoformat(text).year <= 2100:
                return text
        except ValueError:
            pass
    raise ValueError("Date must be a real date in YYYY-MM-DD format (1900-2100)")


def parse_month(text: str) -> str:
    text = (text or "").strip()
    if re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", text) and 1900 <= int(text[:4]) <= 2100:
        return text
    raise ValueError("Month must be in YYYY-MM format (1900-2100)")


def shift_month(month: str, offset: int) -> str:
    year, number = int(month[:4]), int(month[5:7])
    year, index = divmod(year * 12 + number - 1 + offset, 12)
    return f"{year:04d}-{index + 1:02d}"


def month_label(month: str, short: bool = False) -> str:
    first = date(int(month[:4]), int(month[5:7]), 1)
    return first.strftime("%b %Y" if short else "%B %Y")


def clean_note(text: str) -> str:
    note = (text or "").strip()
    if len(note) > MAX_NOTE:
        raise ValueError(f"Description must be {MAX_NOTE} characters or fewer")
    return note


def clean_name(text: str) -> str:
    name = " ".join((text or "").split())
    if not name:
        raise ValueError("Category name is required")
    if len(name) > MAX_NAME:
        raise ValueError(f"Category name must be {MAX_NAME} characters or fewer")
    return name


# ---------------------------------------------------------------- categories
def list_categories(conn, kind: str | None = None):
    sql = (
        "SELECT c.id, c.name, c.kind, COUNT(t.id) AS uses FROM categories c "
        "LEFT JOIN transactions t ON t.category_id = c.id "
    )
    params = []
    if kind:
        sql += "WHERE c.kind = ? "
        params.append(kind)
    sql += "GROUP BY c.id ORDER BY c.kind DESC, c.name"
    return conn.execute(sql, params).fetchall()


def get_category(conn, category_id):
    return conn.execute(
        "SELECT * FROM categories WHERE id = ?", (category_id,)
    ).fetchone()


def add_category(conn, name: str, kind: str) -> int:
    name = clean_name(name)
    if kind not in KINDS:
        raise ValueError("Type must be income or expense")
    try:
        with conn:
            cursor = conn.execute(
                "INSERT INTO categories (name, kind) VALUES (?, ?)", (name, kind)
            )
    except sqlite3.IntegrityError as error:
        raise ValueError(f"The {kind} category '{name}' already exists") from error
    return cursor.lastrowid


def find_or_create_category(conn, name: str, kind: str) -> int:
    """Does not commit; the caller controls the database transaction."""
    row = conn.execute(
        "SELECT id FROM categories WHERE name = ? AND kind = ?", (name, kind)
    ).fetchone()
    if row:
        return row["id"]
    return conn.execute(
        "INSERT INTO categories (name, kind) VALUES (?, ?)", (name, kind)
    ).lastrowid


def delete_category(conn, category_id: int) -> None:
    try:
        with conn:
            conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
    except sqlite3.IntegrityError as error:
        raise ValueError(
            "This category has transactions. Move or delete them first."
        ) from error


# ---------------------------------------------------------------- transactions
def validate_transaction(conn, form) -> tuple[str, int, int, str]:
    occurred = parse_date(form.get("date", ""))
    amount = parse_amount(form.get("amount", ""))
    raw_id = form.get("category_id", "")
    category = None
    if re.fullmatch(r"[0-9]{1,18}", raw_id):
        category = get_category(conn, int(raw_id))
    if category is None:
        raise ValueError("Choose a category")
    return occurred, amount, category["id"], clean_note(form.get("note", ""))


def insert_transaction(conn, occurred, amount_minor, category_id, note) -> int:
    """Does not commit; the caller controls the database transaction."""
    return conn.execute(
        "INSERT INTO transactions (occurred_on, amount_minor, category_id, note) "
        "VALUES (?, ?, ?, ?)",
        (occurred, amount_minor, category_id, note),
    ).lastrowid


def update_transaction(conn, tx_id, occurred, amount_minor, category_id, note) -> None:
    with conn:
        conn.execute(
            "UPDATE transactions SET occurred_on = ?, amount_minor = ?, "
            "category_id = ?, note = ? WHERE id = ?",
            (occurred, amount_minor, category_id, note, tx_id),
        )


def delete_transaction(conn, tx_id: int) -> None:
    with conn:
        conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))


_SELECT_TX = (
    "SELECT t.id, t.occurred_on, t.amount_minor, t.note, t.category_id, "
    "c.name AS category, c.kind FROM transactions t "
    "JOIN categories c ON c.id = t.category_id "
)


def get_transaction(conn, tx_id: int):
    return conn.execute(_SELECT_TX + "WHERE t.id = ?", (tx_id,)).fetchone()


def list_transactions(conn, month=None, category_id=None, search=None, limit=None):
    where, params = [], []
    if month:
        where.append("substr(t.occurred_on, 1, 7) = ?")
        params.append(month)
    if category_id:
        where.append("t.category_id = ?")
        params.append(category_id)
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("t.note LIKE ? ESCAPE '\\'")
        params.append(f"%{escaped}%")
    sql = _SELECT_TX
    if where:
        sql += "WHERE " + " AND ".join(where) + " "
    sql += "ORDER BY t.occurred_on DESC, t.id DESC"
    if limit:
        sql += " LIMIT ?"
        params.append(limit)
    return conn.execute(sql, params).fetchall()


# ---------------------------------------------------------------- budgets
def get_budgets(conn, month: str) -> dict[int, int]:
    rows = conn.execute(
        "SELECT category_id, amount_minor FROM budgets WHERE month = ?", (month,)
    )
    return {row["category_id"]: row["amount_minor"] for row in rows}


def save_budgets(conn, month: str, values: dict[int, int | None]) -> None:
    """Save several budgets at once. A value of None removes that budget."""
    with conn:
        for category_id, amount in values.items():
            if amount is None:
                conn.execute(
                    "DELETE FROM budgets WHERE category_id = ? AND month = ?",
                    (category_id, month),
                )
            else:
                conn.execute(
                    "INSERT INTO budgets (category_id, month, amount_minor) "
                    "VALUES (?, ?, ?) ON CONFLICT (category_id, month) "
                    "DO UPDATE SET amount_minor = excluded.amount_minor",
                    (category_id, month, amount),
                )


def copy_previous_budgets(conn, month: str) -> int:
    """Copy last month's budgets without overwriting ones already set."""
    with conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO budgets (category_id, month, amount_minor) "
            "SELECT category_id, ?, amount_minor FROM budgets WHERE month = ?",
            (month, shift_month(month, -1)),
        )
    return cursor.rowcount


# ---------------------------------------------------------------- reports
def month_totals(conn, month: str) -> dict[str, int]:
    totals = {"income": 0, "expense": 0}
    rows = conn.execute(
        "SELECT c.kind, SUM(t.amount_minor) AS total FROM transactions t "
        "JOIN categories c ON c.id = t.category_id "
        "WHERE substr(t.occurred_on, 1, 7) = ? GROUP BY c.kind",
        (month,),
    )
    for row in rows:
        totals[row["kind"]] = row["total"]
    totals["net"] = totals["income"] - totals["expense"]
    return totals


def spending_by_category(conn, month: str):
    return conn.execute(
        "SELECT c.id, c.name, SUM(t.amount_minor) AS total FROM transactions t "
        "JOIN categories c ON c.id = t.category_id "
        "WHERE c.kind = 'expense' AND substr(t.occurred_on, 1, 7) = ? "
        "GROUP BY c.id ORDER BY total DESC, c.name",
        (month,),
    ).fetchall()


def budget_status(conn, month: str) -> list[dict]:
    budgets = get_budgets(conn, month)
    spent = {r["id"]: r["total"] for r in spending_by_category(conn, month)}
    report = []
    for category in list_categories(conn, "expense"):
        limit = budgets.get(category["id"])
        if limit is None:
            continue
        used = spent.get(category["id"], 0)
        if used > limit:
            state = "over"
        elif used * 100 >= limit * 80:
            state = "warn"
        else:
            state = "ok"
        report.append(
            {
                "name": category["name"],
                "budget": limit,
                "spent": used,
                "remaining": limit - used,
                "percent": used * 100 // limit,
                "state": state,
            }
        )
    return sorted(report, key=lambda item: -item["percent"])


def trend(conn, month: str, count: int = 6) -> list[dict]:
    result = []
    for offset in range(-(count - 1), 1):
        current = shift_month(month, offset)
        result.append(
            {
                "month": current,
                "label": month_label(current, short=True),
                **month_totals(conn, current),
            }
        )
    return result


# ---------------------------------------------------------------- CSV
def _escape_cell(value: str) -> str:
    """Stop spreadsheet programs from running a text cell as a formula."""
    if value.lstrip("'").startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def _unescape_cell(value: str) -> str:
    if value.startswith("'") and value.lstrip("'").startswith(_FORMULA_PREFIXES):
        return value[1:]
    return value


def export_csv(conn) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(CSV_COLUMNS)
    for row in reversed(list_transactions(conn)):
        writer.writerow(
            [
                row["occurred_on"],
                row["kind"],
                _escape_cell(row["category"]),
                to_input(row["amount_minor"]),
                _escape_cell(row["note"]),
            ]
        )
    return output.getvalue()


def import_csv(conn, text: str) -> int:
    """All-or-nothing import. Raises ValueError listing the problems found."""
    reader = csv.DictReader(io.StringIO(text, newline=""))
    parsed, errors = [], []
    try:
        headers = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
        missing = [c for c in CSV_COLUMNS[:4] if c not in headers]
        if missing:
            raise ValueError("Missing CSV column(s): " + ", ".join(missing))
        reader.fieldnames = headers
        for row in reader:
            try:
                if None in row:  # e.g. an unquoted 1,250 would shift the columns
                    raise ValueError(
                        "Too many columns. Put values containing commas in quotes"
                    )
                kind = (row.get("type") or "").strip().lower()
                if kind not in KINDS:
                    raise ValueError("Type must be income or expense")
                parsed.append(
                    (
                        parse_date(row.get("date")),
                        kind,
                        clean_name(_unescape_cell(row.get("category") or "")),
                        parse_amount(row.get("amount")),
                        clean_note(_unescape_cell(row.get("description") or "")),
                    )
                )
            except ValueError as error:
                errors.append(f"Line {reader.line_num}: {error}")
    except csv.Error as error:
        raise ValueError(f"Could not read the CSV file: {error}") from error

    if errors:
        more = f" (and {len(errors) - 5} more)" if len(errors) > 5 else ""
        raise ValueError("Nothing was imported. " + "; ".join(errors[:5]) + more)
    if not parsed:
        raise ValueError("The CSV file has no transactions")

    with conn:
        for occurred, kind, name, amount, note in parsed:
            category_id = find_or_create_category(conn, name, kind)
            insert_transaction(conn, occurred, amount, category_id, note)
    return len(parsed)
