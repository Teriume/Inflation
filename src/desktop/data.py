import csv
import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

import numpy as np

from .. import database, forecast

MONTHS = "Январь Февраль Март Апрель Май Июнь Июль Август Сентябрь Октябрь Ноябрь Декабрь".split()
CATEGORIES = {"all": "Все товары и услуги", "food": "Продукты", "nonfood": "Непродовольственные товары",
              "services": "Услуги"}
METHODS = {"auto": "Автовыбор", "last": "Без изменений", "seasonal": "Сезонная медиана",
           "trend": "Затухающий тренд", "ridge": "Ridge"}
TITLES = {"inflation_yoy": "Инфляция за год", "key_rate": "Ключевая ставка"}


def month(iso: str, short=False):
    d = date.fromisoformat(iso)
    name = MONTHS[d.month - 1]
    return f"{name[:3].lower()} {d.year % 100:02d}" if short else f"{name} {d.year}"


def num(x, digits=2):
    if x is None:
        return "—"
    return f"{x:,.{digits}f}".replace(",", " ").replace(".", ",").replace("-", "−")


def pct(x):
    return num(x) + " %"


def save_csv(path: Path, header, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(header)
        for row in rows:
            writer.writerow(str(round(x, 6)).replace(".", ",") if isinstance(x, float) else x
                            for x in row)


class Snapshot:
    def __init__(self, folder=database.ROOT / "data"):
        self.as_of = date.fromisoformat(json.loads(
            (folder / "sources.json").read_text(encoding="utf-8"))["as_of"])
        with closing(sqlite3.connect(":memory:")) as db:
            database.build(db, folder)
            forecast.evaluate(db)
            self.history = [dict(r) for r in db.execute("""
                SELECT m.*, v.official_yoy, v.official_rate, v.abs_error_pp,
                    v.inflation_diff_pp, v.rate_diff_pp,
                    inflation_mom - lag(inflation_mom) OVER w AS mom_change_pp,
                    real_rate_proxy - lag(real_rate_proxy) OVER w AS real_change_pp
                FROM monthly m JOIN validation v USING(month)
                WINDOW w AS (ORDER BY m.month) ORDER BY m.month
            """)]
            self.lags = db.execute("SELECT * FROM lag_correlations ORDER BY lag_months").fetchall()
            self.scores = db.execute("""
                SELECT * FROM metrics WHERE sample = 'test' ORDER BY target, horizon, mae
            """).fetchall()
            self.prices = {key: db.execute("""
                SELECT month, price_index FROM cpi WHERE category = ? ORDER BY month
            """, (key,)).fetchall() for key in CATEGORIES}
            self.projections = self._projections(db)

    def _projections(self, db):
        data = np.array([[r["inflation_yoy"], r["key_rate"], r["inflation_mom"]]
                         for r in self.history])
        estimates = {h: forecast.candidates(data, h) for h in forecast.HORIZONS}
        result = {}
        for row in db.execute("SELECT * FROM forecast ORDER BY horizon"):
            target, h = row["target"], row["horizon"]
            for model, point in estimates[h][target].items():
                errors = [r[0] for r in db.execute("""
                    SELECT abs(actual - prediction) FROM backtest
                    WHERE target = ? AND horizon = ? AND model = ? AND sample = 'test'
                """, (target, h, model))]
                radius = float(np.quantile(errors, 0.8, method="higher"))
                item = (row["target_month"], point, point - radius, point + radius,
                        model, float(np.mean(errors)))
                result.setdefault((target, model), []).append(item)
                if model == row["model"]:
                    result.setdefault((target, "auto"), []).append(item)
        return result

    def purchasing_power(self, start: int, end: int, amount: float, category: str):
        """Сравнение на конец двух месяцев. Индекс первого месяца уже включён в цену."""
        prices = self.prices[category]
        if not 0 <= start < end < len(prices):
            raise ValueError("Конечный месяц должен быть позже начального.")
        if not np.isfinite(amount) or amount <= 0:
            raise ValueError("Введите положительную сумму.")
        rows = []
        factor = 1.0
        for i in range(start, end + 1):
            period, index = prices[i]
            if i > start:
                factor *= index / 100
            rows.append((period, 100 * (factor - 1), amount * factor, amount / factor))
        return rows
