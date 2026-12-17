from __future__ import annotations

import csv
import json
from datetime import date
from hashlib import sha256
from itertools import groupby
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from . import cbr, rosstat


CATEGORIES = {"01": "all", "02": "food", "03": "nonfood", "04": "services"}
FILES = ("cpi.csv", "rates.csv", "official.csv")


def _digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _write_csv(path: Path, header: tuple[str, ...], rows: list[tuple]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _check_cpi(rows: list[tuple[str, str, float]]) -> None:
    if not rows:
        raise ValueError("Нет данных ИПЦ")
    previous = None
    for month, group in groupby(rows, key=lambda row: row[0]):
        day = date.fromisoformat(month)
        number = day.year * 12 + day.month
        if day.day != 1 or (previous is not None and number != previous + 1):
            raise ValueError(f"Нарушена последовательность месяцев ИПЦ для {month}")
        categories = []
        for _, category, value in group:
            if not isfinite(value) or value <= 0:
                raise ValueError(f"Некорректный ИПЦ за {month} для {category}")
            categories.append(category)
        if sorted(categories) != sorted(CATEGORIES.values()):
            raise ValueError(f"Неверный набор категорий ИПЦ за {month}")
        previous = number


def save_snapshot(
    folder: Path, cpi_url: str, rates_html: bytes, reference_html: bytes, as_of: date
) -> None:
    workbook = folder / "cpi.xlsx"
    cpi = sorted(
        (month, category, value)
        for sheet, category in CATEGORIES.items()
        for month, value in rosstat.parse_cpi(workbook, sheet)
    )
    _check_cpi(cpi)
    rates = cbr.parse_rates(rates_html)
    reference = cbr.parse_reference(reference_html)
    _write_csv(folder / "cpi.csv", ("month", "category", "cpi_index"), cpi)
    _write_csv(folder / "rates.csv", ("day", "rate"), rates)
    _write_csv(folder / "official.csv", ("month", "rate", "yoy"), reference)
    urls = {
        "cpi.csv": cpi_url,
        "rates.csv": cbr.rate_url(as_of),
        "official.csv": cbr.reference_url(as_of),
    }
    files = {name: {"url": url, "sha256": _digest(folder / name)} for name, url in urls.items()}
    files["cpi.csv"]["source_sha256"] = _digest(workbook)
    sources = {"as_of": as_of.isoformat(), "files": files}
    (folder / "sources.json").write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")


def download(folder: Path, ca_file: Path | None = None) -> None:
    as_of = date.today()
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        staging = Path(temp)
        url = rosstat.download_cpi(staging / "cpi.xlsx", ca_file)
        rates = cbr.download_rates(as_of)
        reference = cbr.download_reference(as_of)
        save_snapshot(staging, url, rates, reference, as_of)
        for name in (*FILES, "sources.json"):
            (staging / name).replace(folder / name)


def load(folder: Path) -> tuple[
    list[tuple[str, str, float]], list[tuple[str, float]], list[tuple[str, float, float]]
]:
    sources = json.loads((folder / "sources.json").read_text(encoding="utf-8"))
    for name in FILES:
        if _digest(folder / name) != sources["files"][name]["sha256"]:
            raise ValueError(f"Контрольная сумма SHA-256 не совпадает для {name}")

    with (folder / "cpi.csv").open(encoding="utf-8", newline="") as file:
        cpi = [
            (r["month"], r["category"], float(r["cpi_index"])) for r in csv.DictReader(file)
        ]
    _check_cpi(cpi)
    with (folder / "rates.csv").open(encoding="utf-8", newline="") as file:
        rates = [(r["day"], float(r["rate"])) for r in csv.DictReader(file)]
    with (folder / "official.csv").open(encoding="utf-8", newline="") as file:
        reference = [
            (r["month"], float(r["rate"]), float(r["yoy"])) for r in csv.DictReader(file)
        ]
    return cpi, rates, reference
