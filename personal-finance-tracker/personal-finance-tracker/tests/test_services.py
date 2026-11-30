from datetime import date

import pytest

from finance_tracker import db, services
from finance_tracker.demo import seed_demo


def category(conn, name, kind="expense"):
    return conn.execute(
        "SELECT id FROM categories WHERE name = ? AND kind = ?", (name, kind)
    ).fetchone()["id"]


def add(conn, day, amount, name, kind="expense", note=""):
    with conn:
        return services.insert_transaction(
            conn, day, amount, category(conn, name, kind), note
        )


def test_month_helpers():
    assert services.shift_month("2026-01", -1) == "2025-12"
    assert services.shift_month("2026-12", 1) == "2027-01"
    assert services.month_label("2026-11") == "November 2026"


@pytest.mark.parametrize("value", ["2026-02-30", "20260101", "01/02/2026", "1800-01-01"])
def test_bad_dates_rejected(value):
    with pytest.raises(ValueError):
        services.parse_date(value)


def test_totals_only_include_selected_month(conn):
    add(conn, "2026-11-01", 500000, "Salary", "income")
    add(conn, "2026-11-30", 120000, "Rent")
    add(conn, "2026-10-31", 999, "Rent")
    assert services.month_totals(conn, "2026-11") == {
        "income": 500000,
        "expense": 120000,
        "net": 380000,
    }


@pytest.mark.parametrize(
    "spent, state", [(7999, "ok"), (8000, "warn"), (10000, "warn"), (10001, "over")]
)
def test_budget_states(conn, spent, state):
    services.save_budgets(conn, "2026-11", {category(conn, "Groceries"): 10000})
    add(conn, "2026-11-05", spent, "Groceries")
    [item] = services.budget_status(conn, "2026-11")
    assert item["state"] == state
    assert item["remaining"] == 10000 - spent


def test_budget_update_remove_and_copy(conn):
    rent, food = category(conn, "Rent"), category(conn, "Groceries")
    services.save_budgets(conn, "2026-10", {rent: 100, food: 200})
    services.save_budgets(conn, "2026-11", {rent: 150})
    assert services.copy_previous_budgets(conn, "2026-11") == 1
    assert services.get_budgets(conn, "2026-11") == {rent: 150, food: 200}
    services.save_budgets(conn, "2026-11", {rent: None})
    assert services.get_budgets(conn, "2026-11") == {food: 200}


def test_category_rules(conn):
    with pytest.raises(ValueError, match="already exists"):
        services.add_category(conn, "  rent ", "expense")
    add(conn, "2026-11-01", 100, "Rent")
    with pytest.raises(ValueError, match="has transactions"):
        services.delete_category(conn, category(conn, "Rent"))


def test_deleted_defaults_stay_deleted(conn):
    services.delete_category(conn, category(conn, "Shopping"))
    db.initialise(conn)  # simulates restarting the app
    assert "Shopping" not in [c["name"] for c in services.list_categories(conn)]


def test_search_treats_wildcards_literally(conn):
    add(conn, "2026-11-01", 100, "Other", note="50% off")
    add(conn, "2026-11-01", 100, "Other", note="500 off")
    assert [r["note"] for r in services.list_transactions(conn, search="50%")] == ["50% off"]


def test_csv_round_trip_and_formula_protection(conn):
    notes = ["=SUM(A1:A9)", "'=already quoted", "-refund", 'comma, "quote"', "चाय"]
    for note in notes:
        add(conn, "2026-11-01", 100, "Other", note=note)
    exported = services.export_csv(conn)
    assert ",'=SUM(A1:A9)" in exported
    with conn:
        conn.execute("DELETE FROM transactions")
    assert services.import_csv(conn, exported) == len(notes)
    assert sorted(r["note"] for r in services.list_transactions(conn)) == sorted(notes)


def test_import_is_all_or_nothing(conn):
    text = (
        "date,type,category,amount\n"
        "2026-11-01,expense,Brand New,10\n"
        "2026-13-01,expense,Rent,10\n"
    )
    with pytest.raises(ValueError, match="Line 3"):
        services.import_csv(conn, text)
    assert services.list_transactions(conn) == []
    assert "Brand New" not in [c["name"] for c in services.list_categories(conn)]


def test_import_creates_missing_categories_and_accepts_header_case(conn):
    text = "Date,Type,Category,Amount\r\n2026-11-01,Expense,Pets,250\r\n"
    assert services.import_csv(conn, text) == 1
    assert services.list_transactions(conn)[0]["category"] == "Pets"


@pytest.mark.parametrize("text", ["", "a,b\n1,2\n", "date,type,category,amount\n"])
def test_import_rejects_unusable_files(conn, text):
    with pytest.raises(ValueError):
        services.import_csv(conn, text)


def test_sample_csv_imports(conn):
    from pathlib import Path

    sample = Path(__file__).parents[1] / "sample_data" / "transactions_sample.csv"
    assert services.import_csv(conn, sample.read_text(encoding="utf-8")) == 10


def test_demo_data_never_future_and_refuses_second_run(conn):
    assert seed_demo(conn, today=date(2026, 11, 10)) > 0
    assert max(r["occurred_on"] for r in services.list_transactions(conn)) <= "2026-11-10"
    with pytest.raises(ValueError):
        seed_demo(conn)


def test_import_rejects_unquoted_commas_instead_of_misreading_them(conn):
    text = "date,type,category,amount,description\n2026-11-01,expense,Rent,1,250,May\n"
    with pytest.raises(ValueError, match="Too many columns"):
        services.import_csv(conn, text)
    assert services.list_transactions(conn) == []
