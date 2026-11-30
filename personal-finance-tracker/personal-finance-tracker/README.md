# Personal Finance & Budget Tracker

A small, private web app for tracking income, expenses and monthly budgets.
It runs on your own computer and stores everything in a local SQLite file.
No account, cloud service or internet connection is needed once installed.

Built with **Python, Flask and SQLite**. The only direct dependency is Flask.

![Dashboard showing demo data](docs/dashboard.png)

## Features

- **Dashboard:** income, expenses, net savings, savings rate, spending by category and a 6-month trend
- **Transactions:** add, edit, delete, filter by month or category, search descriptions
- **Monthly budgets:** per-category limits; amber from 80% used, red when exceeded; copy last month's budgets
- **Categories:** ready-made defaults, plus your own
- **CSV import and export:** invalid rows stop the whole import
- **Accurate money:** amounts are stored as integers (paise/cents), not floating point
- Light and dark mode, with a layout that adapts to phone screens

## Quick start

You need **Python 3.11 or newer**.

```bash
git clone https://github.com/YOUR-USERNAME/personal-finance-tracker.git
cd personal-finance-tracker
python -m venv .venv
```

Activate the virtual environment:

| System               | Command                      |
|----------------------|------------------------------|
| Windows (PowerShell) | `.venv\Scripts\Activate.ps1` |
| Windows (cmd)        | `.venv\Scripts\activate.bat` |
| macOS / Linux        | `source .venv/bin/activate`  |

Then install and run:

```bash
pip install -r requirements.txt
python run.py
```

Open <http://127.0.0.1:5000>. Press `Ctrl+C` to stop.
If port 5000 is busy (common on macOS), set the `PORT` variable, for example to `5050`.

### Try it with demo data

On an empty database, this adds up to six months of made-up transactions:

```bash
flask --app finance_tracker seed-demo
```

To remove the demo data, stop the app and delete `instance/finance.db`.
**Do this before entering real records**, because it deletes everything.

## Settings

Set these environment variables before starting the app.

| Variable                | Default               | Purpose                                       |
|-------------------------|-----------------------|-----------------------------------------------|
| `FINANCE_CURRENCY`      | `₹`                   | Currency symbol, e.g. `$`, `€`, `£`           |
| `FINANCE_NUMBER_FORMAT` | `indian`              | `indian` (12,34,567) or `western` (1,234,567) |
| `FINANCE_DB`            | `instance/finance.db` | Database file location (use a full path)      |
| `PORT`                  | `5000`                | Port used by `python run.py`                  |
| `SECRET_KEY`            | generated             | Signs the session cookie                      |

```bash
# macOS / Linux
FINANCE_CURRENCY='$' FINANCE_NUMBER_FORMAT=western python run.py
```

```powershell
# Windows PowerShell
$env:FINANCE_CURRENCY='$'; $env:FINANCE_NUMBER_FORMAT='western'; python run.py
```

Changing the symbol only changes the display; it does not convert amounts.

## CSV format

```csv
date,type,category,amount,description
2026-11-01,income,Salary,85000.00,Monthly salary
2026-11-02,expense,Rent,22000.00,House rent
```

- `date` is `YYYY-MM-DD`, and `type` is `income` or `expense`
- `amount` is positive with up to 2 decimals and no currency symbol. If it contains commas, quote it: `"1,250.50"`
- `description` is optional (maximum 200 characters)
- New categories are created automatically
- Files must be UTF-8 and no larger than 2 MB
- Importing the same file twice creates duplicates
- On export, text that a spreadsheet could run as a formula gets a leading `'`; import removes it again

Try [`sample_data/transactions_sample.csv`](sample_data/transactions_sample.csv)
on an empty database (loading it on top of the demo data would double up).

## Backup, privacy and security

- Your data is in `instance/finance.db`. To make a full backup, stop the app and copy that file.
  CSV export contains transactions only, not budgets.
- `instance/`, database files and files named `transactions*.csv` are listed in `.gitignore`.
  Check `git status` before committing, and never commit real financial data.
- The database is **not encrypted**.
- The app is for **one user on one computer**. It has **no login**.
  **Do not deploy it to the internet or expose it on a network.**
- It includes CSRF protection, a Content-Security-Policy, escaped page output, parameterised
  SQL and a check that accepts only `localhost` and `127.0.0.1` as host names.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest
```

GitHub Actions runs the tests on Python 3.11 to 3.14 for pushes to `main` and for pull requests.

## Project structure

```text
personal-finance-tracker/
├── .github/workflows/ci.yml   # automated tests
├── finance_tracker/
│   ├── __init__.py            # app setup and security
│   ├── db.py                  # database setup and CLI command
│   ├── demo.py                # demo data
│   ├── money.py               # amount parsing and formatting
│   ├── schema.sql             # database tables
│   ├── services.py            # business logic and CSV
│   ├── views.py               # web routes
│   ├── static/                # CSS and JavaScript
│   └── templates/             # HTML pages
├── tests/
├── sample_data/
├── docs/                      # screenshot
├── run.py
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml             # test settings
├── CONTRIBUTING.md
└── LICENSE
```

## Ideas for future work

Recurring transactions, savings goals, accounts and transfers, duplicate detection on import,
charts for custom date ranges, and a login system (required before any hosting).

## License

[MIT](LICENSE)
