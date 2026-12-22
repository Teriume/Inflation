"""Первый запуск с установкой зависимостей только в .venv проекта."""
import os
import subprocess
import sys
import venv
from pathlib import Path


def main():
    if sys.version_info < (3, 10):
        sys.exit("Для запуска нужен Python 3.10 или новее. Рекомендуется Python 3.13.")
    root = Path(__file__).resolve().parent
    env = root / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    requirements = root / "requirements.txt"
    installed = env / ".requirements-installed"
    first_run = not python.is_file()
    if first_run:
        print("Создаём окружение .venv в папке проекта…", flush=True)
        venv.create(env, with_pip=True)
    if first_run or not installed.is_file() or installed.read_bytes() != requirements.read_bytes():
        print("Устанавливаем библиотеки в .venv…", flush=True)
        subprocess.run([python, "-m", "pip", "install", "-r", requirements], check=True)
        installed.write_bytes(requirements.read_bytes())
    return subprocess.call([python, root / "app.py", *sys.argv[1:]], cwd=root)


if __name__ == "__main__":
    sys.exit(main())
