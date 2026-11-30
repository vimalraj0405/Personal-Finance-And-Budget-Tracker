"""SQLite connection handling, first-run setup and CLI commands."""

import sqlite3
from pathlib import Path

import click
from flask import current_app, g
from flask.cli import with_appcontext

DEFAULT_CATEGORIES = {
    "income": ["Salary", "Freelance", "Interest", "Other Income"],
    "expense": [
        "Rent",
        "Groceries",
        "Utilities",
        "Transport",
        "Dining Out",
        "Health",
        "Entertainment",
        "Shopping",
        "Education",
        "Other",
    ],
}

SCHEMA = Path(__file__).with_name("schema.sql")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialise(conn: sqlite3.Connection) -> None:
    """Create tables. Default categories are added to a brand-new database only."""
    is_new = (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'categories'"
        ).fetchone()
        is None
    )
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    if is_new:
        with conn:
            conn.executemany(
                "INSERT INTO categories (name, kind) VALUES (?, ?)",
                [(n, kind) for kind, names in DEFAULT_CATEGORIES.items() for n in names],
            )


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_error=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@click.command("seed-demo")
@with_appcontext
def seed_demo_command():
    """Fill an empty database with six months of demo data."""
    from .demo import seed_demo

    try:
        count = seed_demo(get_db())
    except ValueError as error:
        raise click.ClickException(str(error)) from error
    click.echo(f"Added {count} demo transactions.")


def init_app(app) -> None:
    path = Path(app.config["DATABASE"])
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(str(path))
    try:
        initialise(conn)
    finally:
        conn.close()
    app.teardown_appcontext(close_db)
    app.cli.add_command(seed_demo_command)
