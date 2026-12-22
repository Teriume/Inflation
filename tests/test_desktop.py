import csv
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QProcess, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from app import Window, configure
from src import database, forecast
from src.desktop.data import month, num, pct, save_csv


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)
        cls.window = Window()
        cls.window.show()
        cls.addClassCleanup(cls.window.close)
        cls.app.processEvents()
        cls.snapshot = cls.window.stack.widget(0).data

    def page(self, index):
        self.window.nav.group.button(index).click()
        self.app.processEvents()
        self.assertEqual(self.window.stack.currentIndex(), index)
        return self.window.stack.currentWidget()

    def test_auto_forecast_agrees_with_sql(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        database.build(db, database.ROOT / "data")
        forecast.evaluate(db)
        for r in db.execute("SELECT * FROM forecast"):
            pred = self.snapshot.projections[r["target"], "auto"][r["horizon"] - 1]
            self.assertEqual(pred[:5], (r["target_month"], r["prediction"], r["lower_80"],
                                        r["upper_80"], r["model"]))

    def test_calendar_and_plot(self):
        page = self.page(0)
        page.period.setCurrentIndex(0)
        page.prev.click()
        self.assertEqual(page.period.currentIndex(), 1)
        page.ranges.group.button(0).click()
        plot = page.plot
        self.assertEqual(len(plot.dates), 12)
        QTest.mouseClick(plot, Qt.MouseButton.LeftButton, pos=plot.area().topLeft().toPoint())
        self.assertEqual(page.period.currentIndex(), 11)
        self.assertEqual(page.cards[0].value.text(), pct(self.snapshot.history[-12]["inflation_yoy"]))
        page.period.setCurrentIndex(len(page.history) - 1)
        self.assertFalse(page.prev.isEnabled())
        self.assertEqual(len(plot.dates), len(page.history))

    def test_model_selection(self):
        page = self.page(1)
        for i in range(2):
            page.target.setCurrentIndex(i)
            for model in range(page.method.count()):
                page.method.setCurrentIndex(model)
                for j, steps in enumerate([1, 3, 6]):
                    page.horizon.group.button(j).click()
                    self.assertEqual(len(page.export[1]), steps)
                    self.assertEqual(page.view.rowCount(), steps)
                    self.assertEqual(len(page.plot.dates), 13 + steps)
                    self.assertEqual(page.point.text(), pct(page.export[1][-1][1]))

    def test_comparison_follows_selected_month(self):
        page = self.page(0)
        record = next(r for r in page.history if r["month"] == "2016-04-01")
        page.period.setCurrentIndex(page.period.findData(record["month"]))
        self.assertEqual(page.compare_values["official_yoy"].text(), "7,30 %")
        self.assertEqual(page.compare_values["inflation_diff_pp"].text(), "−0,0634 п. п.")
        page.compare.click()
        self.app.processEvents()
        view = self.window.stack.currentWidget().view
        index = view.currentRow()
        self.assertGreaterEqual(index, 0)
        self.assertEqual(view.item(index, 0).text(), month(record["month"]))
        self.assertEqual(view.item(index, 3).text(), num(record["inflation_diff_pp"], 4))
        self.assertEqual(view.item(index, 6).text(), "0,00")
        page.period.setCurrentIndex(0)

    def test_comparison_year_and_export(self):
        page = self.page(4)
        page.year.setCurrentText("2024")
        self.addCleanup(page.year.setCurrentIndex, 0)
        records = [r for r in self.snapshot.history if r["month"].startswith("2024")]
        self.assertEqual(page.view.rowCount(), len(records))
        self.assertEqual(page.stats[0].text(), "12 из 12 мес.")
        self.assertIn(num(sum(r["abs_error_pp"] for r in records) / 12, 4), page.stats[1].text())
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "Сверка с ЦБ.csv"
            save_csv(path, *page.export)
            with path.open(encoding="utf-8-sig", newline="") as stream:
                header, *rows = csv.reader(stream, delimiter=";")
        self.assertEqual(len(header), len(set(header)))
        self.assertEqual(len(rows), 12)
        for row, record in zip(rows, reversed(records)):
            self.assertEqual(row[0], month(record["month"]))
            for value, key in zip(row[1:], page.KEYS):
                self.assertAlmostEqual(float(value.replace(",", ".")), record[key], places=6)

    def test_update_failure_keeps_previous_view(self):
        page = self.page(4)
        self.window.refresh.setEnabled(False)
        with patch.object(QMessageBox, "warning") as warn:
            self.window.finished(1, QProcess.ExitStatus.NormalExit)
        warn.assert_called_once()
        self.assertIs(self.window.stack.currentWidget(), page)
        self.assertTrue(self.window.refresh.isEnabled())
        self.assertEqual(self.window.state.text(), self.window.status)

    def test_small_window_and_render(self):
        original_size = self.window.size()
        self.addCleanup(self.window.resize, original_size)
        self.window.resize(940, 600)
        for i in range(5):
            page = self.page(i)
            self.assertTrue(page.isVisible())
            self.assertFalse(page.grab().isNull())
            self.assertIsNotNone(page.export)

    def test_calc_excludes_base_month(self):
        all_prices = self.snapshot.prices["all"]
        end = len(all_prices) - 1
        rows = self.snapshot.purchasing_power(end - 1, end, 100, "all")
        self.assertAlmostEqual(rows[-1][2], all_prices[-1][1])
        for key in ("all", "services", "food", "nonfood"):
            rows = self.snapshot.purchasing_power(end - 12, end, 2500, key)
            field = "inflation_yoy" if key == "all" else key + "_yoy"
            self.assertAlmostEqual(rows[-1][1], self.snapshot.history[-1][field])
            self.assertAlmostEqual(rows[-1][2] * rows[-1][3], 2500**2)

    def test_calc_rejects_reversed_period(self):
        page = self.page(2)
        page.start.setCurrentIndex(0)
        page.end.setCurrentIndex(12)
        self.assertIsNone(page.export)
        self.assertEqual(page.plot.dates, [])
        page.start.setCurrentIndex(24)
        self.assertEqual(len(page.export[1]), 13)
        page.category.setCurrentIndex(2)
        page.amount.setValue(3500)
        self.assertEqual(page.export[1][0][2], 3500)

    def test_filtered_table_and_export(self):
        page = self.page(3)
        page.section.setCurrentIndex(0)
        page.year.setCurrentText("2024")
        self.assertEqual(page.view.rowCount(), 12)
        for i in range(1, 4):
            page.section.setCurrentIndex(i)
            self.assertEqual(page.view.rowCount(), (12, 25, 36)[i - 1])
        with tempfile.TemporaryDirectory() as temp:
            for name, save in [("rows.csv", self.window.save_table), ("shot.png", self.window.save_image)]:
                path = Path(temp) / name
                with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
                    save()
                self.assertGreater(path.stat().st_size, 200)
            lines = (Path(temp) / "rows.csv").read_text(encoding="utf-8-sig").splitlines()
            self.assertEqual(len(lines), 37)
            self.assertIn("MAE", lines[0])
