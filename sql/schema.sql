PRAGMA foreign_keys = ON;

CREATE TABLE cpi (
    month TEXT NOT NULL CHECK (month IS date(month, 'start of month')),
    category TEXT NOT NULL CHECK (category IN ('all', 'food', 'nonfood', 'services')),
    price_index REAL NOT NULL CHECK (price_index > 0),
    PRIMARY KEY (category, month)
);

CREATE TABLE rates (
    day TEXT PRIMARY KEY NOT NULL CHECK (day IS date(day)),
    rate REAL NOT NULL CHECK (rate >= 0)
);

CREATE TABLE official (
    month TEXT PRIMARY KEY NOT NULL CHECK (month IS date(month, 'start of month')),
    key_rate REAL NOT NULL,
    inflation_yoy REAL NOT NULL
);

CREATE TABLE backtest (
    sample TEXT NOT NULL CHECK (sample IN ('validation', 'test')),
    origin TEXT NOT NULL,
    target_month TEXT NOT NULL,
    horizon INTEGER NOT NULL CHECK (horizon BETWEEN 1 AND 6),
    target TEXT NOT NULL CHECK (target IN ('inflation_yoy', 'key_rate')),
    model TEXT NOT NULL,
    actual REAL NOT NULL,
    prediction REAL NOT NULL,
    PRIMARY KEY (origin, horizon, target, model),
    CHECK (target_month = date(origin, '+' || horizon || ' months'))
);

CREATE TABLE forecast (
    origin TEXT NOT NULL,
    target_month TEXT NOT NULL,
    horizon INTEGER NOT NULL,
    target TEXT NOT NULL,
    model TEXT NOT NULL,
    prediction REAL NOT NULL,
    lower_80 REAL NOT NULL,
    upper_80 REAL NOT NULL,
    PRIMARY KEY (horizon, target),
    CHECK (lower_80 <= prediction AND prediction <= upper_80)
);
