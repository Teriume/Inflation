import math
import sqlite3
import statistics
import unittest
from datetime import date, timedelta

from src.database import ROOT, build, validate
from src.forecast import evaluate


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = sqlite3.connect(":memory:")
        cls.addClassCleanup(cls.db.close)
        build(cls.db, ROOT / "data")
        evaluate(cls.db)

    def test_november_2026(self):
        row = self.db.execute("SELECT * FROM monthly WHERE month = '2026-11-01'").fetchone()
        expected = {
            "inflation_mom": 0.81, "inflation_yoy": 7.280671, "inflation_ytd": 6.938468,
            "food_yoy": 5.973316, "nonfood_yoy": 5.558616, "services_yoy": 11.053424,
            "key_rate": 14.0, "spread_pp": 6.719329, "real_rate_proxy": 6.263318,
        }
        for field, value in expected.items():
            with self.subTest(field=field):
                self.assertAlmostEqual(row[field], value, places=6)

    def test_annual_inflation_is_product_of_twelve_indices(self):
        rows = self.db.execute("""
            SELECT price_index, inflation_yoy FROM prices WHERE category = 'all' ORDER BY month
        """).fetchall()
        for i, (_, yoy) in enumerate(rows):
            if i < 11:
                self.assertIsNone(yoy)
            else:
                factor = math.prod(index / 100 for index, _ in rows[i - 11:i + 1])
                self.assertAlmostEqual(yoy, 100 * (factor - 1))

    def test_rate_at_month_end_and_change(self):
        row = self.db.execute("""
            SELECT rate_date, key_rate, rate_change_pp FROM monthly WHERE month = '2022-04-01'
        """).fetchone()
        self.assertEqual(tuple(row), ("2022-04-29", 17.0, -3.0))
        first = self.db.execute("SELECT rate_change_pp FROM monthly ORDER BY month LIMIT 1")
        self.assertIsNone(first.fetchone()[0])

    def test_official_series(self):
        rows = self.db.execute("SELECT * FROM validation WHERE month <= '2026-11-01'").fetchall()
        self.assertEqual(len(rows), 159)
        self.assertTrue(all(r["key_rate"] == r["official_rate"] for r in rows))
        worst = max(rows, key=lambda r: r["abs_error_pp"])
        self.assertEqual(worst["month"], "2016-04-01")
        self.assertAlmostEqual(worst["abs_error_pp"], 0.06339287)

    def test_rate_leads_inflation(self):
        data = self.db.execute("SELECT key_rate, inflation_yoy FROM monthly ORDER BY month")
        rates, inflation = zip(*data)
        rows = self.db.execute("SELECT * FROM lag_correlations ORDER BY lag_months").fetchall()
        self.assertEqual([r[0] for r in rows], list(range(25)))
        for lag, pairs, corr in rows:
            self.assertEqual(pairs, len(rates) - lag)
            self.assertAlmostEqual(corr, statistics.correlation(rates[:pairs], inflation[lag:]))

    def test_comparison_validates_both_series(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        build(db, ROOT / "data")
        for sql, reason in [
            ("DELETE FROM official", "нет данных"),
            ("UPDATE official SET key_rate = key_rate + 0.01", "ставка отличается"),
            ("UPDATE official SET inflation_yoy = inflation_yoy - 1", "по инфляции"),
        ]:
            with self.subTest(sql=sql):
                db.execute("SAVEPOINT change")
                db.execute(sql + " WHERE month = '2024-12-01'")
                with self.assertRaisesRegex(ValueError, "2024-12.*" + reason):
                    validate(db)
                db.execute("ROLLBACK TO change")
                db.execute("RELEASE change")
        validate(db)

    def test_validation_precedes_test(self):
        end = self.db.execute("SELECT max(target_month) FROM backtest WHERE sample = 'validation'")
        start = self.db.execute("SELECT min(origin) FROM backtest WHERE sample = 'test'")
        self.assertEqual(end.fetchone()[0], "2022-12-01")
        self.assertEqual(start.fetchone()[0], "2022-12-01")
        trials = self.db.execute("SELECT DISTINCT origin, target_month, horizon FROM backtest")
        for origin, target, horizon in trials:
            self.assertEqual(target, self.shift_month(origin, horizon))

    def test_future_changes_do_not_affect_earlier_predictions_or_selection(self):
        other = sqlite3.connect(":memory:")
        self.addCleanup(other.close)
        build(other, ROOT / "data")
        other.execute("""
            UPDATE monthly SET key_rate = 25, inflation_yoy = 30, inflation_mom = 2
            WHERE month >= '2023-01-01'
        """)
        evaluate(other)
        predictions = """
            SELECT origin, horizon, target, model, prediction FROM backtest
            WHERE origin < '2023-01-01' ORDER BY origin, horizon, target, model
        """
        selection = "SELECT horizon, target, model FROM forecast ORDER BY horizon, target"
        for query in (predictions, selection):
            self.assertEqual(self.db.execute(query).fetchall(), other.execute(query).fetchall())

    def test_selection_uses_validation_errors(self):
        for target, h, model in self.db.execute("SELECT target, horizon, model FROM forecast"):
            scores = self.db.execute("""
                SELECT mae, rmse, model FROM metrics
                WHERE sample = 'validation' AND target = ? AND horizon = ?
            """, (target, h))
            self.assertEqual(model, min(map(tuple, scores))[2])

    def test_metrics(self):
        for sample, target, h, model, count, mae, rmse, bias in self.db.execute("SELECT * FROM metrics"):
            rows = self.db.execute("""
                SELECT actual, prediction FROM backtest
                WHERE sample = ? AND target = ? AND horizon = ? AND model = ?
            """, (sample, target, h, model))
            errors = [prediction - actual for actual, prediction in rows]
            self.assertEqual(count, len(errors))
            self.assertAlmostEqual(mae, statistics.mean(map(abs, errors)))
            self.assertAlmostEqual(rmse, math.sqrt(statistics.mean(e**2 for e in errors)))
            self.assertAlmostEqual(bias, statistics.mean(errors))

    @staticmethod
    def shift_month(month, horizon):
        day = date.fromisoformat(month)
        for _ in range(horizon):
            day = (day + timedelta(days=32)).replace(day=1)
        return day.isoformat()

    def test_forecast_dates_and_bounds(self):
        last = self.db.execute("SELECT max(month) FROM monthly").fetchone()[0]
        for target in ("inflation_yoy", "key_rate"):
            query = "SELECT * FROM forecast WHERE target = ? ORDER BY horizon"
            forecasts = self.db.execute(query, (target,)).fetchall()
            self.assertEqual([r["horizon"] for r in forecasts], list(range(1, 7)))
            for row in forecasts:
                self.assertEqual(row["origin"], last)
                self.assertEqual(row["target_month"], self.shift_month(last, row["horizon"]))
                self.assertLessEqual(row["lower_80"], row["prediction"])
                self.assertLessEqual(row["prediction"], row["upper_80"])
