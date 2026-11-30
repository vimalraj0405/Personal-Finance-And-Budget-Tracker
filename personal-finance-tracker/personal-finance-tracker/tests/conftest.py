import pytest

from finance_tracker import create_app, db


@pytest.fixture
def app(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-key",
            "DATABASE": str(tmp_path / "test.db"),
            "CURRENCY_SYMBOL": "₹",
            "NUMBER_FORMAT": "indian",
        }
    )


@pytest.fixture
def conn(app):
    connection = db.connect(app.config["DATABASE"])
    yield connection
    connection.close()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def post(client):
    """POST with a valid CSRF token, the same way a real form does."""
    with client.session_transaction() as session:
        session["csrf_token"] = "token"

    def _post(url, data=None, **kwargs):
        return client.post(url, data={"csrf_token": "token", **(data or {})}, **kwargs)

    return _post
