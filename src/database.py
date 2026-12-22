import csv
import math
import sqlite3
from pathlib import Path

from . import dataset

ROOT = Path(__file__).resolve().parents[1]
MAX_INFLATION_DIFF_PP = 0.1


def validate(db: sqlite3.Connection) -> None:
    problem = db.execute("""
        SELECT month, official_rate, rate_diff_pp, abs_error_pp FROM validation
        WHERE official_rate IS NULL OR rate_diff_pp <> 0 OR abs_error_pp > ?
        ORDER BY month LIMIT 1
    """, (MAX_INFLATION_DIFF_PP,)).fetchone()
    if problem:
        month, rate, rate_diff, error = problem
        if rate is None:
            reason = "в таблице ЦБ нет данных за месяц"
        elif rate_diff:
            difference = f"{abs(rate_diff):.2f}".replace(".", ",")
            reason = f"ставка отличается на {difference} п. п."
        else:
            difference = f"{error:.4f}".replace(".", ",")
            limit = str(MAX_INFLATION_DIFF_PP).replace(".", ",")
            reason = f"расхождение по инфляции {difference} п. п. превышает {limit} п. п."
        raise ValueError(f"Сверка с ЦБ за {month[:7]} не пройдена — {reason}")

    first, last, count = db.execute(
        "SELECT min(month), max(month), count(*) FROM monthly"
    ).fetchone()
    last_cpi = db.execute("SELECT max(month) FROM cpi").fetchone()[0]
    if first != "2013-09-01" or last != last_cpi:
        raise ValueError("Нет ставки для первого или последнего месяца анализа")
    expected = (int(last[:4]) - int(first[:4])) * 12 + int(last[5:7]) - int(first[5:7]) + 1
    if count != expected:
        raise ValueError("В совместном ряду есть пропущенные месяцы")


def build(db: sqlite3.Connection, folder: Path) -> None:
    db.row_factory = sqlite3.Row
    for func in (math.log, math.exp, math.sqrt):
        name = "ln" if func is math.log else func.__name__
        db.create_function(name, 1, func, deterministic=True)

    def run_sql(name):
        db.executescript((ROOT / "sql" / name).read_text(encoding="utf-8"))

    cpi, rates, reference = dataset.load(folder)
    run_sql("schema.sql")
    db.executemany("INSERT INTO cpi VALUES (?, ?, ?)", cpi)
    db.executemany("INSERT INTO rates VALUES (?, ?)", rates)
    db.executemany("INSERT INTO official VALUES (?, ?, ?)", reference)
    run_sql("monthly.sql")
    run_sql("analysis.sql")
    validate(db)


def export_tables(db: sqlite3.Connection, folder: Path) -> None:
    tables = {
        "monthly": "month", "annual": "year", "lag_correlations": "lag_months",
        "validation": "month", "metrics": "sample, target, horizon, model",
        "backtest": "origin, target, horizon, model", "forecast": "horizon, target",
    }
    for table, order in tables.items():
        rows = db.execute(f"SELECT * FROM {table} ORDER BY {order}")
        with (folder / f"{table}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(col[0] for col in rows.description)
            for row in rows:
                writer.writerow(round(x, 6) if isinstance(x, float) else x for x in row)
