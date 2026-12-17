import re
import ssl
from hashlib import sha256
from http.client import HTTPSConnection
from io import BytesIO
from math import isfinite
from pathlib import Path

import certifi
from openpyxl import load_workbook


ROSSTAT = "rosstat.gov.ru"
CA_SHA256 = "d26d2d0231b7c39f92cc738512ba54103519e4405d68b5bd703e9788ca8ecf31"
GROUPS = {
    "01": "товары и услуги",
    "02": "продовольственные товары",
    "03": "непродовольственные товары",
    "04": "услуги",
}
MONTHS = (
    "январь", "февраль", "март", "апрель", "май", "июнь",
    "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
)


def _get(host: str, path: str, context: ssl.SSLContext) -> bytes:
    connection = HTTPSConnection(host, timeout=30, context=context)
    try:
        headers = {"User-Agent": "Mozilla/5.0 (compatible; Python CPI research project)"}
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            raise OSError(f"{host}{path} вернул HTTP {response.status}")
        return response.read()
    finally:
        connection.close()


def _rosstat_context(ca_file: Path | None) -> ssl.SSLContext:
    if ca_file is not None:
        return ssl.create_default_context(cafile=ca_file)
    context = ssl.create_default_context(cafile=certifi.where())
    pem = _get("gu-st.ru", "/content/lending/russian_trusted_root_ca_pem.crt", context)
    der = ssl.PEM_cert_to_DER_cert(pem.decode("ascii"))
    if sha256(der).hexdigest() != CA_SHA256:
        raise ValueError("Изменился отпечаток корневого сертификата для сайта Росстата")
    return ssl.create_default_context(cadata=der)


def download_cpi(path: Path, ca_file: Path | None = None) -> str:
    context = _rosstat_context(ca_file)
    page = _get(ROSSTAT, "/statistics/price/", context).decode("utf-8")
    match = re.search(r'href="(/storage/mediabank/ipc_mes_[\w.-]+\.xlsx)"', page)
    if not match:
        raise ValueError("Росстат изменил ссылку на таблицу месячных ИПЦ")
    url_path = match.group(1)
    data = _get(ROSSTAT, url_path, context)
    for sheet in GROUPS:
        parse_cpi(BytesIO(data), sheet)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return f"https://{ROSSTAT}{url_path}"


def parse_cpi(path: Path | BytesIO, sheet: str = "01") -> list[tuple[str, float]]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = list(workbook[sheet].iter_rows(max_row=17, values_only=True))
    finally:
        workbook.close()

    title = str(rows[0][0]).lower()
    if f"цен на {GROUPS[sheet]}" not in title or "по российской федерации" not in title:
        raise ValueError(f"Изменилась категория ИПЦ на листе {sheet}")
    if rows[4][0] != "к концу предыдущего месяца" or tuple(r[0] for r in rows[5:]) != MONTHS:
        raise ValueError(f"Изменилась структура месячных индексов на листе {sheet}")

    years = [(col, year) for col, year in enumerate(rows[3][1:], 1) if year is not None]
    if not years or [y for _, y in years] != list(range(1991, 1991 + len(years))):
        raise ValueError(f"Неполный набор лет на листе {sheet}")
    result = []
    for col, year in years:
        for month, row in enumerate(rows[5:], 1):
            value = row[col]
            if value is None and year == years[-1][1] and month > 1:
                if any(r[col] is not None for r in rows[5 + month:]):
                    raise ValueError(f"Пропущен ИПЦ за {year}-{month:02d}")
                break
            if not isinstance(value, (int, float)) or not isfinite(value) or value <= 0:
                raise ValueError(f"Некорректный ИПЦ за {year}-{month:02d} на листе {sheet}")
            result.append((f"{year}-{month:02d}-01", float(value)))
    return result
