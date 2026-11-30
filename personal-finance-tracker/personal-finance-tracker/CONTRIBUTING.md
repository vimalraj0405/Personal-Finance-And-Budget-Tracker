# Contributing

1. Fork the repository and create a branch: `git checkout -b feature/my-change`
2. Install the tools: `pip install -r requirements-dev.txt`
3. Make your change and add a test for it.
4. Run `python -m pytest`; all tests should pass.
5. Open a pull request describing what changed and why.

## Guidelines

- Keep money as integers (paise/cents). Do not use `float` for amounts.
- Put business rules in `services.py` and keep `views.py` thin.
- Every `<form method="post">` needs the hidden `csrf_token` field.
- Do not add inline scripts or `style="..."` attributes (blocked by the security policy).
- Never commit real financial data.
