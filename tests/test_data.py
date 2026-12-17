import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src import dataset
from src.database import ROOT


class DataTests(unittest.TestCase):
    def test_hash_check(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "data"
            shutil.copytree(ROOT / "data", path)
            with (path / "rates.csv").open("a") as out:
                out.write("2026-12-01,10.5\n")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                dataset.load(path)

    def test_missing_month_and_wrong_category(self):
        cpi, _, _ = dataset.load(ROOT / "data")
        for rows in (cpi[:4] + cpi[8:], cpi[:3], cpi[:3] + cpi[:1]):
            with self.subTest(rows=rows[:5]), self.assertRaises(ValueError):
                dataset._check_cpi(rows)
