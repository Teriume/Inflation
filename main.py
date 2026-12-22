import argparse
import shutil
import sqlite3
from contextlib import ExitStack, closing
from pathlib import Path
from tempfile import TemporaryDirectory

from src import chart, database, dataset, forecast, report
from src.database import ROOT


def publish(staging: Path, refresh: bool):
    """Вернуть прежний набор файлов, если, например, Excel заблокировал CSV."""
    outputs = [(staging, ROOT / "results")]
    if refresh:
        outputs.append((staging / "data", ROOT / "data"))
    with ExitStack() as rollback:
        for folder, destination in outputs:
            destination.mkdir(exist_ok=True)
            backup = staging / "backup" / destination.name
            backup.mkdir(parents=True)
            for path in sorted(folder.iterdir()):
                if not path.is_file():
                    continue
                target = destination / path.name
                old = backup / path.name
                if target.exists():
                    shutil.copy2(target, old)
                path.replace(target)
                if old.exists():
                    rollback.callback(old.replace, target)
                else:
                    rollback.callback(target.unlink)
        rollback.pop_all()


def run(refresh: bool = False, ca_file: Path | None = None):
    data = ROOT / "data"
    results = ROOT / "results"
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
        publish(staging, refresh)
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
    except PermissionError as error:
        filename = error.filename2 or error.filename
        parser.exit(1, f"Нет доступа к файлу {filename}. Закройте открытые таблицы и повторите расчёт.\n")
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(1, f"Не удалось завершить расчёт. {error}\n")
