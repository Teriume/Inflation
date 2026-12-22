from __future__ import annotations

import math
import ssl
from datetime import date, datetime
from html.parser import HTMLParser
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import certifi


def _url(page: str, start: str, end: date | None) -> str:
    query = urlencode({
        "UniDbQuery.Posted": "True",
        "UniDbQuery.From": start,
        "UniDbQuery.To": (end or date.today()).strftime("%d.%m.%Y"),
    })
    return f"https://www.cbr.ru/{page}/?{query}"


def rate_url(end: date | None = None) -> str:
    return _url("hd_base/KeyRate", "17.09.2013", end)


def reference_url(end: date | None = None) -> str:
    return _url("statistics/ddkp/infl", "17.09.2013", end)


def _download(url: str) -> bytes:
    context = ssl.create_default_context(cafile=certifi.where())
    request = Request(url, headers={"User-Agent": "Python economics course project"})
    with urlopen(request, timeout=40, context=context) as response:
        return response.read()


def download_rates(end: date | None = None) -> bytes:
    return _download(rate_url(end))


def download_reference(end: date | None = None) -> bytes:
    return _download(reference_url(end))


class _Table(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.row: list[str] = []
        self.cell: str | None = None
        self.active = False

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.active = "data" in (dict(attrs).get("class") or "").split()
        elif self.active and tag == "tr":
            self.row = []
        elif self.active and tag == "td":
            self.cell = ""

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag == "table":
            self.active = False
        elif tag == "td" and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif self.active and tag == "tr" and self.row:
            self.rows.append(self.row)


def _rows(html: bytes | str, columns: int) -> list[list[str]]:
    table = _Table()
    table.feed(html.decode("utf-8-sig") if isinstance(html, bytes) else html)
    table.close()
    if not table.rows or any(len(row) != columns for row in table.rows):
        raise ValueError("Таблица Банка России пуста или её формат изменился")
    if len({row[0] for row in table.rows}) != len(table.rows):
        raise ValueError("В таблице Банка России повторяются даты")
    return table.rows


def _number(text: str) -> float:
    value = float(text.replace(",", "."))
    if not math.isfinite(value):
        raise ValueError(f"Некорректное значение в таблице Банка России: {text!r}")
    return value


def parse_rates(html: bytes | str) -> list[tuple[str, float]]:
    return sorted(
        (datetime.strptime(day, "%d.%m.%Y").date().isoformat(), _number(rate))
        for day, rate in _rows(html, 2)
    )


def parse_reference(html: bytes | str) -> list[tuple[str, float, float]]:
    return sorted(
        (datetime.strptime(month, "%m.%Y").date().isoformat(), _number(rate), _number(yoy))
        for month, rate, yoy, _ in _rows(html, 4)
    )
