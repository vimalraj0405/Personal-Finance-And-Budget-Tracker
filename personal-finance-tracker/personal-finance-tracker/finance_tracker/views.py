"""Web routes."""

import re
from datetime import date

from flask import (
    Blueprint,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from . import services
from .db import get_db
from .money import parse_amount, to_input

bp = Blueprint("main", __name__)


def selected_month(source) -> str:
    try:
        return services.parse_month(source.get("month", ""))
    except ValueError:
        return date.today().strftime("%Y-%m")


def month_nav(month: str) -> dict:
    previous, following = services.shift_month(month, -1), services.shift_month(month, 1)
    return {
        "month": month,
        "label": services.month_label(month),
        "previous": previous if previous >= "1900-01" else None,
        "next": following if following <= "2100-12" else None,
    }


@bp.get("/")
def dashboard():
    conn, month = get_db(), selected_month(request.args)
    totals = services.month_totals(conn, month)
    savings_rate = (
        round(totals["net"] * 100 / totals["income"]) if totals["income"] else None
    )
    spending = services.spending_by_category(conn, month)
    # Start the trend no earlier than the first supported month.
    history = services.trend(conn, max(month, "1900-06"))
    return render_template(
        "dashboard.html",
        nav=month_nav(month),
        totals=totals,
        savings_rate=savings_rate,
        budgets=services.budget_status(conn, month),
        spending=spending,
        spending_max=max((r["total"] for r in spending), default=0),
        trend=history,
        trend_max=max((max(r["income"], r["expense"]) for r in history), default=0),
        recent=services.list_transactions(conn, month=month, limit=5),
    )


@bp.get("/transactions")
def transactions():
    conn = get_db()
    raw_month = request.args.get("month")
    if raw_month == "":  # the user cleared the month box: show everything
        month = ""
    else:
        month = selected_month(request.args)
    category_id = request.args.get("category_id", type=int)
    if category_id is not None and not 0 < category_id < 2**62:
        category_id = None
    search = request.args.get("q", "").strip()[: services.MAX_NOTE]
    rows = services.list_transactions(conn, month or None, category_id, search)
    income = sum(r["amount_minor"] for r in rows if r["kind"] == "income")
    expense = sum(r["amount_minor"] for r in rows if r["kind"] == "expense")
    return render_template(
        "transactions.html",
        rows=rows,
        categories=services.list_categories(conn),
        month=month,
        category_id=category_id,
        search=search,
        income=income,
        expense=expense,
    )


def _transaction_form(tx_id=None):
    conn = get_db()
    existing = None
    if tx_id is not None:
        existing = services.get_transaction(conn, tx_id)
        if existing is None:
            abort(404)

    status = 200
    if request.method == "POST":
        values = request.form
        try:
            data = services.validate_transaction(conn, request.form)
        except ValueError as error:
            flash(str(error), "error")
            status = 400
        else:
            if existing:
                services.update_transaction(conn, tx_id, *data)
                flash("Transaction updated.", "success")
            else:
                with conn:
                    services.insert_transaction(conn, *data)
                flash("Transaction added.", "success")
            return redirect(url_for("main.transactions", month=data[0][:7]))
    elif existing:
        values = {
            "date": existing["occurred_on"],
            "amount": to_input(existing["amount_minor"]),
            "category_id": str(existing["category_id"]),
            "note": existing["note"],
        }
    else:
        values = {"date": date.today().isoformat()}

    return (
        render_template(
            "transaction_form.html",
            values=values,
            categories=services.list_categories(conn),
            editing=existing is not None,
        ),
        status,
    )


@bp.route("/transactions/new", methods=["GET", "POST"])
def new_transaction():
    return _transaction_form()


@bp.route("/transactions/<int:tx_id>/edit", methods=["GET", "POST"])
def edit_transaction(tx_id):
    if tx_id >= 2**62:
        abort(404)
    return _transaction_form(tx_id)


@bp.post("/transactions/<int:tx_id>/delete")
def delete_transaction(tx_id):
    if tx_id >= 2**62:
        abort(404)
    services.delete_transaction(get_db(), tx_id)
    flash("Transaction deleted.", "success")
    return redirect(url_for("main.transactions", month=request.form.get("month", "")))


@bp.route("/budgets", methods=["GET", "POST"])
def budgets():
    conn = get_db()
    month = selected_month(request.form if request.method == "POST" else request.args)
    categories = services.list_categories(conn, "expense")
    submitted, status = None, 200

    if request.method == "POST":
        values, errors = {}, []
        for category in categories:
            field = f"budget_{category['id']}"
            if field not in request.form:
                continue
            raw = request.form[field].strip()
            try:
                # Blank or zero means "no budget for this category".
                is_zero = re.fullmatch(r"0+(\.0{1,2})?", raw) is not None
                values[category["id"]] = (
                    None if raw == "" or is_zero else parse_amount(raw)
                )
            except ValueError as error:
                errors.append(f"{category['name']}: {error}")
        if errors:
            for message in errors:
                flash(message, "error")
            submitted, status = request.form, 400
        else:
            services.save_budgets(conn, month, values)
            flash("Budgets saved.", "success")
            return redirect(url_for("main.budgets", month=month))

    return (
        render_template(
            "budgets.html",
            nav=month_nav(month),
            categories=categories,
            current=services.get_budgets(conn, month),
            submitted=submitted,
        ),
        status,
    )


@bp.post("/budgets/copy")
def copy_budgets():
    month = selected_month(request.form)
    count = services.copy_previous_budgets(get_db(), month)
    if count:
        flash(f"Copied {count} budget(s) from the previous month.", "success")
    else:
        flash("There was nothing new to copy from the previous month.", "error")
    return redirect(url_for("main.budgets", month=month))


@bp.route("/categories", methods=["GET", "POST"])
def categories():
    conn = get_db()
    if request.method == "POST":
        try:
            services.add_category(
                conn, request.form.get("name", ""), request.form.get("kind", "")
            )
            flash("Category added.", "success")
        except ValueError as error:
            flash(str(error), "error")
        return redirect(url_for("main.categories"))
    return render_template("categories.html", categories=services.list_categories(conn))


@bp.post("/categories/<int:category_id>/delete")
def delete_category(category_id):
    if category_id >= 2**62:
        abort(404)
    try:
        services.delete_category(get_db(), category_id)
        flash("Category deleted.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("main.categories"))


@bp.route("/import", methods=["GET", "POST"])
def import_data():
    status = 200
    if request.method == "POST":
        upload = request.files.get("file")
        try:
            if upload is None or not upload.filename:
                raise ValueError("Choose a CSV file first")
            try:
                text = upload.read().decode("utf-8-sig")
            except UnicodeDecodeError as error:
                raise ValueError("Save the file as UTF-8 CSV and try again") from error
            count = services.import_csv(get_db(), text)
        except ValueError as error:
            flash(str(error), "error")
            status = 400
        else:
            flash(f"Imported {count} transaction(s).", "success")
            return redirect(url_for("main.transactions", month=""))
    return render_template("import.html"), status


@bp.get("/export.csv")
def export_data():
    # The byte-order mark helps Excel recognise the file as UTF-8.
    body = "﻿" + services.export_csv(get_db())
    return Response(
        body,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=transactions.csv"},
    )
