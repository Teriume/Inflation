import unittest
from datetime import date
from io import BytesIO

from openpyxl import Workbook

from src.cbr import parse_rates, parse_reference, reference_url
from src.rosstat import parse_cpi


def cpi_book(**changes):
    book = Workbook()
    sheet = book.active
    sheet.title = "01"
    sheet["A1"] = "Индексы потребительских цен на товары и услуги по Российской Федерации"
    sheet["B4"], sheet["C4"] = 1991, 1992
    sheet["A5"] = "к концу предыдущего месяца"
    months = "январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь"
    for month in months.split():
        sheet.append([month, 101])
    sheet["C6"], sheet["C7"] = 105.5, 99.3
    for cell, value in changes.items():
        sheet[cell] = value
    stream = BytesIO()
    book.save(stream)
    stream.seek(0)
    return stream


class BankOfRussiaTests(unittest.TestCase):
    def test_reference_uses_full_cbr_period(self):
        self.assertEqual(reference_url(date(2026, 12, 21)),
                         "https://www.cbr.ru/statistics/ddkp/infl/?UniDbQuery.Posted=True"
                         "&UniDbQuery.From=17.09.2013&UniDbQuery.To=21.12.2026")

    def test_rates_in_chronological_order(self):
        html = """
            <table><tr><td>Посторонняя таблица</td></tr></table>
            <table class="data">
              <tr><th>Дата</th><th>Ставка</th></tr>
              <tr><td>01.03.2024</td><td> 12,25 </td></tr>
              <tr><td>29.02.2024</td><td>11,50</td></tr>
            </table>
        """
        self.assertEqual(parse_rates(html.encode()), [("2024-02-29", 11.5), ("2024-03-01", 12.25)])

    def test_monthly_reference_ignores_target(self):
        html = """<table class="data"><tr>
            <td>09.2013</td><td>5,50</td><td>6,14</td><td>—</td>
        </tr></table>"""
        self.assertEqual(parse_reference(html), [("2013-09-01", 5.5, 6.14)])

    def test_invalid_rate_rows(self):
        row = "<tr><td>01.03.2024</td><td>12,25</td></tr>"
        for rows in ("", row * 2, row.replace("12,25", "NaN"), "<tr><td>01.03.2024</td></tr>"):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                parse_rates(f'<table class="data">{rows}</table>')


class RosstatTests(unittest.TestCase):
    def test_incomplete_latest_year(self):
        values = parse_cpi(cpi_book())
        self.assertEqual(len(values), 14)
        self.assertEqual(values[-3:], [
            ("1991-12-01", 101.0), ("1992-01-01", 105.5), ("1992-02-01", 99.3)
        ])

    def test_invalid_cpi_or_structure(self):
        cases = [
            {"C9": 103}, {"B7": None}, {"C7": 0},
            {"C4": 1993}, {"A5": "к декабрю"}, {"A1": "ИПЦ на услуги"},
        ]
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                parse_cpi(cpi_book(**changes))
