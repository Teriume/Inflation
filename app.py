import os
import sys
from importlib.util import find_spec
from pathlib import Path

if __name__ == "__main__" and find_spec("PySide6") is None:
    env = Path(__file__).resolve().parent / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if python.is_file() and Path(sys.prefix).resolve() != env:
        os.execv(str(python), [str(python), *sys.argv])
    sys.exit("Установите пакеты проекта командой python -m pip install -r requirements.txt")

from PySide6.QtCore import QProcess, QSize
from PySide6.QtGui import QFont, QPalette, QColor
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QLabel, QMainWindow, QMenu,
                               QMessageBox, QStackedWidget, QWidget)

from src.database import ROOT
from src.desktop.controls import STYLE, Tabs, box, button, icon, row, text
from src.desktop.data import Snapshot, save_csv
from src.desktop.pages import Calculator, Overview, Projection, Tables
from src.desktop.plots import INK, MUTED, TEAL


def configure(app):
    app.setApplicationName("Инфляция")
    app.setWindowIcon(icon("logo"))
    app.setStyle("Fusion")
    palette = app.palette()
    for role, color in [(QPalette.ColorRole.WindowText, INK), (QPalette.ColorRole.Text, INK),
                        (QPalette.ColorRole.Base, "white"), (QPalette.ColorRole.Window, "#F3F5F9"),
                        (QPalette.ColorRole.Button, "white"), (QPalette.ColorRole.ButtonText, INK)]:
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    if sys.platform == "darwin":
        app.setFont(QFont("Helvetica Neue"))
    app.setStyleSheet(STYLE)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Инфляция и ставка  ·  Россия")
        self.setMinimumSize(980, 660)
        self.resize(1200, 780)
        body = QWidget()
        body.setObjectName("root")
        self.setCentralWidget(body)
        layout = box(body, 0)
        header = QFrame()
        header.setObjectName("top")
        top = box(header, 10, 0, True)
        top.setContentsMargins(26, 0, 26, 0)
        logo = QLabel()
        logo.setPixmap(icon("logo").pixmap(QSize(33, 33), self.devicePixelRatioF()))
        top.addWidget(logo)
        top.addWidget(text("Инфляция", 19, INK, True))
        top.addSpacing(15)
        self.nav = Tabs(["Обзор", "Прогноз", "Калькулятор", "Данные"], nav=True)
        top.addWidget(self.nav)
        top.addStretch()
        self.refresh = button(" Обновить", symbol="refresh")
        self.refresh.setToolTip("Скачать данные Росстата и Банка России и пересчитать показатели")
        self.refresh.clicked.connect(self.download)
        self.export = button(" Экспорт", "primary", "save")
        menu = QMenu(self.export)
        menu.addAction("Таблица текущего раздела (CSV)", self.save_table)
        menu.addAction("Снимок окна (PNG)", self.save_image)
        self.export.setMenu(menu)
        top.addWidget(self.refresh)
        top.addWidget(self.export)
        layout.addWidget(header)
        self.stack = QStackedWidget()
        self.stack.setContentsMargins(26, 20, 26, 0)
        layout.addWidget(self.stack, 1)
        self.source = text("", 12, MUTED)
        self.state = text("", 12, TEAL, True)
        bottom = row(self.source, None, self.state)
        bottom.setContentsMargins(28, 12, 28, 14)
        layout.addLayout(bottom)
        self.nav.group.idClicked.connect(self.stack.setCurrentIndex)
        self.job = QProcess(self)
        self.job.setWorkingDirectory(str(ROOT))
        self.job.finished.connect(self.finished)
        self.job.errorOccurred.connect(self.process_error)
        self.reload()

    def reload(self):
        data = Snapshot()
        pages = [page(data) for page in (Overview, Projection, Calculator, Tables)]
        while self.stack.count():
            old = self.stack.widget(0)
            self.stack.removeWidget(old)
            old.deleteLater()
        for page in pages:
            self.stack.addWidget(page)
        self.stack.setCurrentIndex(self.nav.group.checkedId())
        self.source.setText(f"Росстат   ·   Банк России      /      Данные от {data.as_of:%d.%m.%Y}")
        self.status = f"●   Проверено по данным ЦБ  ·  {len(data.history)} мес."
        self.state.setText(self.status)

    def download(self):
        if self.job.state() != QProcess.ProcessState.NotRunning:
            return
        self.refresh.setEnabled(False)
        self.state.setText("Загрузка данных и пересчёт…")
        self.job.start(sys.executable, [str(ROOT / "main.py"), "--refresh"])

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.refresh.setEnabled(True)
            self.state.setText(self.status)
            QMessageBox.warning(self, "Не удалось запустить обновление", self.job.errorString())

    def finished(self, code, status):
        self.refresh.setEnabled(True)
        try:
            if code or status != QProcess.ExitStatus.NormalExit:
                reason = bytes(self.job.readAllStandardError()).decode("utf-8", "replace")
                raise ValueError(reason.strip().split("\n")[-1] or "Процесс был прерван.")
            self.reload()
        except Exception as exc:
            self.state.setText(self.status)
            QMessageBox.warning(self, "Обновление не выполнено",
                                f"В окне остались прежние данные.\n\n{exc}")

    def closeEvent(self, event):
        if self.job.state() != QProcess.ProcessState.NotRunning:
            event.ignore()
            self.state.setText("Дождитесь окончания обновления перед закрытием")
            return
        super().closeEvent(event)

    def save_table(self):
        data = self.stack.currentWidget().export
        if data is None:
            QMessageBox.information(self, "Неверные даты", "Проверьте выбранный период.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт таблицы", "inflation.csv", "CSV (*.csv)")
        if path:
            try:
                save_csv(Path(path), *data)
            except OSError as exc:
                QMessageBox.warning(self, "Ошибка записи", str(exc))

    def save_image(self):
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить снимок", "inflation.png", "PNG (*.png)")
        if path and not self.grab().save(path, "PNG"):
            QMessageBox.warning(self, "Ошибка записи", "Не удалось сохранить изображение.")


def main():
    app = QApplication(sys.argv)
    configure(app)
    try:
        window = Window()
    except Exception as exc:
        QMessageBox.critical(None, "Не удалось открыть приложение", str(exc))
        return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
