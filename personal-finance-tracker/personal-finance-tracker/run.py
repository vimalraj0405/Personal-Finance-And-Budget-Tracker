"""Start the app on your own computer: python run.py"""

import os

from finance_tracker import create_app

app = create_app()

if __name__ == "__main__":
    # Bound to 127.0.0.1 on purpose: the app has no login screen.
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))
