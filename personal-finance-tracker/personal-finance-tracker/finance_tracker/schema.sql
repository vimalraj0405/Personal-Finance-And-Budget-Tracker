CREATE TABLE IF NOT EXISTS categories (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL COLLATE NOCASE,
    kind  TEXT NOT NULL CHECK (kind IN ('income', 'expense')),
    UNIQUE (name, kind)
);

CREATE TABLE IF NOT EXISTS transactions (
    id            INTEGER PRIMARY KEY,
    occurred_on   TEXT NOT NULL,                       -- YYYY-MM-DD
    amount_minor  INTEGER NOT NULL CHECK (amount_minor > 0),
    category_id   INTEGER NOT NULL REFERENCES categories (id) ON DELETE RESTRICT,
    note          TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions (occurred_on);

CREATE TABLE IF NOT EXISTS budgets (
    category_id   INTEGER NOT NULL REFERENCES categories (id) ON DELETE CASCADE,
    month         TEXT NOT NULL,                       -- YYYY-MM
    amount_minor  INTEGER NOT NULL CHECK (amount_minor > 0),
    PRIMARY KEY (category_id, month)
);
