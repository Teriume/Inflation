import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import main
from src import dataset
from src.database import ROOT


class DataTests(unittest.TestCase):
    def test_locked_file_rolls_back_export_and_input_changes(self):
        with TemporaryDirectory() as temp, patch.object(main, "ROOT", Path(temp)):
            root = Path(temp)
            staging = root / "new"
            for folder in (root / "results", root / "data", staging / "data"):
                folder.mkdir(parents=True)
            output = root / "results" / "report.md"
            original = root / "data" / "cpi.csv"
            output.write_bytes(b"old report")
            original.write_bytes(b"old CPI")
            (staging / "report.md").write_bytes(b"new report")
            (staging / "monthly.csv").write_bytes(b"new table")
            (staging / "data" / "cpi.csv").write_bytes(b"new CPI")
            locked = staging / "data" / "rates.csv"
            locked.write_bytes(b"new rates")
            replace = Path.replace

            def fail_on_rates(path, target):
                if path == locked:
                    raise PermissionError("locked")
                return replace(path, target)

            with patch.object(Path, "replace", fail_on_rates), self.assertRaises(PermissionError):
                main.publish(staging, refresh=True)
            self.assertEqual(original.read_bytes(), b"old CPI")
            self.assertEqual(output.read_bytes(), b"old report")
            self.assertFalse((root / "results" / "monthly.csv").exists())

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
