import os
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

if __name__ == "__main__" and any(find_spec(pkg) is None for pkg in
                                  ("PySide6", "numpy", "openpyxl", "certifi", "matplotlib")):
    env = Path(__file__).resolve().parent / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if python.is_file() and Path(sys.prefix).resolve() != env:
        sys.exit(subprocess.call([str(python), *sys.argv]))
    sys.exit("Установите зависимости в окружение проекта или запустите start.py")

from PySide6.QtCore import QProcess, QProcessEnvironment, QSize, QTimer
from PySide6.QtGui import QFont, QPalette, QColor
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QLabel, QMainWindow, QMenu,
                               QMessageBox, QStackedWidget, QWidget)

from src.database import ROOT
from src.desktop.controls import STYLE, Tabs, box, button, icon, row, text
from src.desktop.data import Snapshot, save_csv
from src.desktop.pages import Calculator, Comparison, Overview, Projection, Tables
from src.desktop.plots import INK, MUTED


def configure(app):
    app.setApplicationName("Инфляция")
    app.setWindowIcon(icon("logo"))
    app.setStyle("Fusion")
    palette = app.palette()
    for role, color in [(QPalette.ColorRole.WindowText, INK), (QPalette.ColorRole.Text, INK),
                        (QPalette.ColorRole.Base, "white"), (QPalette.ColorRole.Window, "white"),
                        (QPalette.ColorRole.Highlight, "#DCEBE9"), (QPalette.ColorRole.HighlightedText, INK),
                        (QPalette.ColorRole.Button, "white"), (QPalette.ColorRole.ButtonText, INK)]:
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    if sys.platform == "darwin":
        app.setFont(QFont("Helvetica Neue"))
    app.setStyleSheet(STYLE)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Инфляция и ключевая ставка в России")
        self.setMinimumSize(940, 600)
        available = self.screen().availableGeometry()
        self.resize(min(1200, available.width() - 24), min(780, available.height() - 48))
        body = QWidget()
        body.setObjectName("root")
        self.setCentralWidget(body)
        layout = box(body, 0)
        header = QFrame()
        header.setObjectName("top")
        top = box(header, 10, 0, True)
        top.setContentsMargins(30, 0, 30, 0)
        logo = QLabel()
        logo.setPixmap(icon("logo").pixmap(QSize(25, 25), self.devicePixelRatioF()))
        top.addWidget(logo)
        top.addWidget(text("Инфляция", 19, INK, True))
        top.addSpacing(15)
        self.nav = Tabs(["Обзор", "Прогноз", "Калькулятор", "Данные", "Сверка с ЦБ"], nav=True)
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
        self.stack.setContentsMargins(30, 18, 30, 0)
        layout.addWidget(self.stack, 1)
        self.source = text("", 12, MUTED)
        self.state = text("", 12, MUTED)
        bottom = row(self.source, None, self.state)
        bottom.setContentsMargins(30, 10, 30, 12)
        layout.addLayout(bottom)
        self.nav.group.idClicked.connect(self.stack.setCurrentIndex)
        self.job = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        self.job.setProcessEnvironment(env)
        self.job.setWorkingDirectory(str(ROOT))
        self.job.finished.connect(self.finished)
        self.job.errorOccurred.connect(self.process_error)
        self.reload()

    def reload(self):
        data = Snapshot()
        pages = [page(data) for page in (Overview, Projection, Calculator, Tables, Comparison)]
        pages[0].compare.clicked.connect(self.open_comparison)
        while self.stack.count():
            old = self.stack.widget(0)
            self.stack.removeWidget(old)
            old.deleteLater()
        for page in pages:
            self.stack.addWidget(page)
        self.stack.setCurrentIndex(self.nav.group.checkedId())
        self.source.setText("Источники — Росстат и Банк России")
        self.status = f"Данные обновлены {data.as_of:%d.%m.%Y}"
        self.state.setText(self.status)

    def open_comparison(self):
        iso = self.stack.widget(0).period.currentData()
        self.nav.group.button(4).click()
        self.stack.currentWidget().select_month(iso)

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
    smoke_test = "--smoke-test" in sys.argv
    try:
        window = Window()
    except Exception as exc:
        if smoke_test:
            raise
        QMessageBox.critical(None, "Не удалось открыть приложение", str(exc))
        return 1
    window.show()
    if smoke_test:
        def verify():
            if not window.windowHandle().isExposed() or window.grab().isNull():
                app.exit(1)
                return
            print(f"Qt {app.platformName()} — окно открыто, разделов {window.stack.count()}")
            window.close()

        QTimer.singleShot(800, verify)
        QTimer.singleShot(10000, lambda: app.exit(1))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
