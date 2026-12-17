import sqlite3

import numpy as np

TARGETS = ("inflation_yoy", "key_rate")
HORIZONS = range(1, 7)
FIRST_ORIGIN = "2019-12-01"
SPLIT = "2022-12-01"
PENALTY = 30.0


def ridge(x: np.ndarray, y: np.ndarray, point: np.ndarray) -> float:
    """Регрессия с L2-штрафом. Средние и масштабы считаем на обучающей выборке."""
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale < 1e-10] = 1.0
    z = (x - mean) / scale
    matrix = z.T @ z + PENALTY * np.eye(z.shape[1])
    weights = np.linalg.solve(matrix, z.T @ (y - y.mean()))
    return float(y.mean() + ((point - mean) / scale) @ weights)


def features(yoy, rate, mom, horizon):
    """На дату t известны месяцы, которые выйдут из годового окна к t + h."""
    rows = []
    for t in range(11, len(yoy)):
        outgoing = mom[t - 11:t - 11 + horizon].sum()
        rows.append([
            yoy[t], rate[t], yoy[t] - yoy[t - 1], rate[t] - rate[t - 1],
            yoy[t] - yoy[t - 3], rate[t] - rate[t - 3], mom[t], outgoing,
        ])
    return np.array(rows)


def candidates(history, horizon):
    """Прогноз изменения двух показателей по известной части ряда."""
    yoy, rate, mom_pct = history.T
    mom = 100 * np.log1p(mom_pct / 100)
    x = features(yoy, rate, mom, horizon)
    result = {}
    for target, values in zip(TARGETS, (yoy, rate)):
        delta = values[11 + horizon:] - values[11:-horizon]
        change = ridge(x[:-horizon], delta, x[-1])
        result[target] = {"last": float(values[-1]), "ridge": float(values[-1] + change)}

    # Заменяем выбывающие месяцы медианами тех же месяцев за последние пять лет.
    seasons = mom[-60:].reshape(5, 12)[:, :horizon]
    delta_log = (np.median(seasons, axis=0) - seasons[-1]).sum()
    result["inflation_yoy"]["seasonal"] = float((100 + yoy[-1]) * np.exp(delta_log / 100) - 100)

    # Среднее изменение ставки за три месяца постепенно затухает.
    trend = (rate[-1] - rate[-4]) / 3
    result["key_rate"]["trend"] = float(rate[-1] + trend * sum(0.7**i for i in range(horizon)))
    return result


def evaluate(db: sqlite3.Connection) -> None:
    rows = db.execute("""
        SELECT month, inflation_yoy, key_rate, inflation_mom FROM monthly ORDER BY month
    """).fetchall()
    dates = [r[0] for r in rows]
    values = np.array([r[1:] for r in rows])
    if dates[-1] < "2025-01-01":
        raise ValueError("Для выбранных периодов проверки нужны данные по январь 2025 года")

    for h in HORIZONS:
        trials = []
        for t in range(dates.index(FIRST_ORIGIN), len(rows) - h):
            if dates[t + h] <= SPLIT:
                sample = "validation"
            elif dates[t] >= SPLIT:
                sample = "test"
            else:
                continue
            predictions = candidates(values[:t + 1], h)
            for i, target in enumerate(TARGETS):
                for model, estimate in predictions[target].items():
                    trials.append((sample, dates[t], dates[t + h], h, target, model,
                                   float(values[t + h, i]), estimate))
        db.executemany("INSERT INTO backtest VALUES (?, ?, ?, ?, ?, ?, ?, ?)", trials)
        future = candidates(values, h)
        for target in TARGETS:
            model = db.execute("""
                SELECT model FROM metrics
                WHERE sample = 'validation' AND target = ? AND horizon = ?
                ORDER BY mae, rmse, model LIMIT 1
            """, (target, h)).fetchone()[0]
            errors = db.execute("""
                SELECT abs(actual - prediction) FROM backtest
                WHERE sample = 'test' AND target = ? AND horizon = ? AND model = ?
            """, (target, h, model)).fetchall()
            radius = float(np.quantile([r[0] for r in errors], 0.8, method="higher"))
            point = future[target][model]
            db.execute("""
                INSERT INTO forecast VALUES (?, date(?, '+' || ? || ' months'),
                                              ?, ?, ?, ?, ?, ?)
            """, (dates[-1], dates[-1], h, h, target, model, point, point - radius, point + radius))
    db.commit()
