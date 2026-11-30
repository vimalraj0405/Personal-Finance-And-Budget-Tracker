import io

import pytest

from finance_tracker import services


def category_id(conn, name):
    return str(
        conn.execute("SELECT id FROM categories WHERE name = ?", (name,)).fetchone()[0]
    )


@pytest.mark.parametrize(
    "url",
    [
        "/",
        "/?month=2026-11",
        "/?month=garbage",
        "/?month=1900-01",
        "/?month=2100-12",
        "/transactions",
        "/transactions?month=&category_id=99999999999999999999999",
        "/transactions/new",
        "/budgets",
        "/categories",
        "/import",
        "/export.csv",
    ],
)
def test_pages_load(client, url):
    assert client.get(url).status_code == 200


def test_add_edit_delete_transaction(client, post, conn):
    form = {
        "date": "2026-11-15",
        "amount": "1,234.50",
        "category_id": category_id(conn, "Groceries"),
        "note": "Weekly shop",
    }
    assert post("/transactions/new", form).status_code == 302
    [row] = services.list_transactions(conn)
    assert row["amount_minor"] == 123450
    assert "Weekly shop" in client.get("/transactions?month=2026-11").text

    edit_url = f"/transactions/{row['id']}/edit"
    assert 'value="1234.50"' in client.get(edit_url).text
    assert post(edit_url, {**form, "amount": "99"}).status_code == 302
    assert services.list_transactions(conn)[0]["amount_minor"] == 9900

    assert post(f"/transactions/{row['id']}/delete").status_code == 302
    assert services.list_transactions(conn) == []


@pytest.mark.parametrize(
    "bad",
    [{"amount": "-1"}, {"date": "nope"}, {"category_id": "9999"}, {"category_id": "x"}],
)
def test_invalid_transaction_is_rejected(post, conn, bad):
    form = {"date": "2026-11-15", "amount": "10", "category_id": "5", **bad}
    assert post("/transactions/new", form).status_code == 400
    assert services.list_transactions(conn) == []


def test_missing_transaction_is_404(client):
    assert client.get("/transactions/12345/edit").status_code == 404


def test_user_text_is_escaped(client, post, conn):
    post(
        "/transactions/new",
        {
            "date": "2026-11-15",
            "amount": "10",
            "category_id": category_id(conn, "Other"),
            "note": "<script>alert(1)</script>",
        },
    )
    page = client.get("/transactions?month=2026-11").text
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page


def test_budgets_save_validate_and_show(client, post, conn):
    rent = category_id(conn, "Rent")
    response = post("/budgets", {"month": "2026-11", f"budget_{rent}": "20000"})
    assert response.status_code == 302
    assert "20000.00" in client.get("/budgets?month=2026-11").text
    assert "₹20,000.00" in client.get("/?month=2026-11").text

    response = post("/budgets", {"month": "2026-11", f"budget_{rent}": "lots"})
    assert response.status_code == 400
    assert services.get_budgets(conn, "2026-11") == {int(rent): 2000000}

    response = post("/budgets", {"month": "2026-11", f"budget_{rent}": "."})
    assert response.status_code == 400
    assert services.get_budgets(conn, "2026-11") == {int(rent): 2000000}

    post("/budgets", {"month": "2026-11", f"budget_{rent}": "0"})
    assert services.get_budgets(conn, "2026-11") == {}


def test_categories_add_and_delete(post, conn):
    post("/categories", {"name": "Pets", "kind": "expense"})
    pets = category_id(conn, "Pets")
    post(f"/categories/{pets}/delete")
    assert "Pets" not in [c["name"] for c in services.list_categories(conn)]


def test_upload_and_download(client, post, conn):
    data = b"\xef\xbb\xbfdate,type,category,amount,description\n2026-11-01,income,Salary,500,Pay\n"
    response = post(
        "/import",
        {"file": (io.BytesIO(data), "in.csv")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 302
    exported = client.get("/export.csv")
    assert "2026-11-01,income,Salary,500.00,Pay" in exported.get_data(as_text=True)
    assert "attachment" in exported.headers["Content-Disposition"]


def test_non_utf8_upload_is_rejected(post):
    response = post(
        "/import",
        {"file": (io.BytesIO(b"\xff\xfe\x00bad"), "in.csv")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400


@pytest.mark.parametrize("token", [None, "wrong", "ünï"])
def test_post_without_valid_csrf_token_is_blocked(client, token):
    data = {"name": "X", "kind": "expense"}
    if token:
        data["csrf_token"] = token
    assert client.post("/categories", data=data).status_code == 400


def test_foreign_host_is_blocked_and_headers_set(client):
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 400
    assert client.get("/", headers={"Host": "127.0.0.1:5000"}).status_code == 200
    assert "default-src 'self'" in client.get("/").headers["Content-Security-Policy"]


def test_seed_demo_command(app):
    runner = app.test_cli_runner()
    assert "Added" in runner.invoke(args=["seed-demo"]).output
    assert runner.invoke(args=["seed-demo"]).exit_code != 0
