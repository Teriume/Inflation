import argparse
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from src import chart, database, dataset, forecast, report
from src.database import ROOT


def run(refresh: bool = False, ca_file: Path | None = None):
    data = ROOT / "data"
    results = ROOT / "results"
    results.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=ROOT) as temp:
        staging = Path(temp)
        inputs = staging / "data" if refresh else data
        if refresh:
            dataset.download(inputs, ca_file)
        with closing(sqlite3.connect(staging / "analysis.sqlite3")) as db:
            database.build(db, inputs)
            forecast.evaluate(db)
            database.export_tables(db, staging)
            chart.draw(db, staging / "overview.png")
            summary = report.write(db, staging / "report.md", inputs)
        if refresh:
            data.mkdir(exist_ok=True)
            for path in inputs.iterdir():
                path.replace(data / path.name)
        for path in staging.iterdir():
            if path.is_file():
                path.replace(results / path.name)
    print(summary)
    print(f"Отчёт и результаты в {results}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Инфляция и ключевая ставка в России. По умолчанию используются данные из data/.",
        epilog="Python 3.10+  •  python -m pip install -r requirements.txt  •  "
               "python -m unittest discover -s tests",
    )
    parser.add_argument("--refresh", action="store_true", help="Загрузить новые данные Росстата и ЦБ")
    parser.add_argument("--ca-file", type=Path, help="Свой файл CA в формате PEM для сайта Росстата")
    args = parser.parse_args()
    if args.ca_file and not args.refresh:
        parser.error("--ca-file применяется вместе с --refresh")
    try:
        run(args.refresh, args.ca_file)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(1, f"Не удалось завершить расчёт. {error}\n")
