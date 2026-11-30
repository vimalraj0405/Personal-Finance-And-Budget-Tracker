"""Personal Finance & Budget Tracker: a small, local-first Flask app."""

import os
import secrets
from pathlib import Path

from flask import Flask, abort, request, session

from . import db, money
from .views import bp

__version__ = "1.0.0"


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    instance = Path(app.instance_path)

    app.config.from_mapping(
        DATABASE=os.environ.get("FINANCE_DB", str(instance / "finance.db")),
        CURRENCY_SYMBOL=os.environ.get("FINANCE_CURRENCY", "₹"),
        NUMBER_FORMAT=os.environ.get("FINANCE_NUMBER_FORMAT", "indian"),
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,  # upload limit for CSV import
        # Only answer to local host names (blocks DNS-rebinding attacks).
        TRUSTED_HOSTS=["localhost", "127.0.0.1"],
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)

    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or _load_secret_key(
            instance
        )

    db.init_app(app)
    app.register_blueprint(bp)

    @app.template_filter("money")
    def money_filter(minor):
        return money.format_money(
            minor, app.config["CURRENCY_SYMBOL"], app.config["NUMBER_FORMAT"]
        )

    app.add_template_filter(money.to_input, "amount_input")

    def csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        return session["csrf_token"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            expected = session.get("csrf_token", "")
            supplied = request.form.get("csrf_token", "")
            if not expected or not secrets.compare_digest(
                expected.encode(), supplied.encode()
            ):
                abort(400, "Your form expired. Go back, reload the page and retry.")

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    return app


def _load_secret_key(instance: Path) -> str:
    """Create a random secret key on first run and reuse it afterwards."""
    instance.mkdir(parents=True, exist_ok=True)
    path = instance / "secret_key"
    if path.exists():
        key = path.read_text(encoding="utf-8").strip()
        if key:
            return key
    key = secrets.token_hex(32)
    path.write_text(key, encoding="utf-8")
    path.chmod(0o600)
    return key
