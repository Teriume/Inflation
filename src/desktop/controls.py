from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .data import num
from .plots import BLUE, BORDER, INK, MUTED, Spark, path, pen

STYLE = """
QWidget { color: #17233b; font-size: 14px; }
QWidget#root { background: #f3f5f9; }
QFrame#top { background: white; border-bottom: 1px solid #dfe5ee; }
QFrame#panel { background: white; border: 1px solid #e0e6f0; border-radius: 16px; }
QFrame#segment { background: #f0f3f9; border-radius: 9px; }
QPushButton, QComboBox, QDoubleSpinBox {
    background: white; border: 1px solid #d7dfeb; border-radius: 8px;
    padding: 0 12px; min-height: 34px; font-size: 13px; font-weight: 500;
}
QPushButton:hover, QComboBox:hover, QDoubleSpinBox:focus { background: #f6f8ff; border-color: #93a6f9; }
QPushButton:pressed { background: #e6ecff; }
QPushButton:disabled { color: #bdc5d3; border-color: #e5e9f2; }
QPushButton#primary { background: #3056eb; color: white; border: none; padding: 0 16px; min-height: 36px; }
QPushButton#primary:hover { background: #2146d3; }
QPushButton#primary::menu-indicator { image: none; width: 0px; }
QPushButton#nav { background: transparent; color: #596883; border: none; border-radius: 0;
    border-bottom: 3px solid transparent; padding: 3px 14px 0; font-size: 14px; font-weight: 600; }
QPushButton#nav:checked { color: #3056eb; border-bottom-color: #3056eb; }
QPushButton#nav:hover { color: #3056eb; background: #f6f8ff; }
QPushButton#choice { background: transparent; color: #576984; min-height: 28px;
    border: 1px solid transparent; border-radius: 6px; padding: 0 11px; font-size: 12px; }
QPushButton#choice:hover { color: #3056eb; }
QPushButton#choice:checked { background: white; border-color: #dce3f0; color: #3056eb; font-weight: 600; }
QPushButton#link { background: transparent; padding: 0 2px; min-height: 23px; border: 0;
    color: #3056eb; font-size: 13px; font-weight: 600; }
QPushButton#link:hover { color: #173ab8; text-decoration: underline; }
QPushButton#arrow { padding: 0; min-width: 34px; }
QComboBox { padding-right: 29px; }
QComboBox::drop-down { border: none; width: 0; }
QComboBox QAbstractItemView, QMenu { background: white; color: #17233b; padding: 5px;
    selection-background-color: #eaf0ff; selection-color: #234ccf; border: 1px solid #d7dfeb; }
QComboBox QAbstractItemView::item { min-height: 26px; }
QMenu::item { padding: 8px 15px; }
QMenu::item:selected { background: #eaf0ff; color: #234ccf; }
QTableWidget { background: white; border: none; alternate-background-color: #f8fafd;
    selection-background-color: #eaf0ff; selection-color: #17233b; gridline-color: #edf0f6; }
QTableWidget::item { padding: 2px 6px; border: 0; }
QHeaderView::section { border: none; background: #f0f3f9; padding: 9px 5px; font-size: 12px;
    color: #4d607d; font-weight: 600; }
QToolTip { color: white; background: #182844; padding: 6px; border: 0; }
QDialog, QMessageBox { background: white; }
"""


def box(parent=None, gap=10, padding=0, horizontal=False):
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    layout.setContentsMargins(padding, padding, padding, padding)
    layout.setSpacing(gap)
    return layout


def row(*args, gap=10):
    layout = box(gap=gap, horizontal=True)
    for part in args:
        if part is None:
            layout.addStretch()
        elif isinstance(part, QWidget):
            layout.addWidget(part)
        else:
            layout.addLayout(part)
    return layout


def panel(padding=20, gap=12):
    widget = QFrame()
    widget.setObjectName("panel")
    return widget, box(widget, gap, padding)


def text(value="", size=14, color=INK, bold=False, wrap=False):
    label = QLabel(value)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(wrap)
    label.setStyleSheet(f"font-size: {size}px; color: {color}; font-weight: {600 if bold else 400};")
    return label


def icon(symbol, color=INK):
    pix = QPixmap(72, 72)
    pix.fill(Qt.GlobalColor.transparent)
    with QPainter(pix) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(3, 3)
        stroke = pen(color, 1.8)
        if symbol == "logo":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(BLUE))
            p.drawRoundedRect(QRectF(0, 0, 24, 24), 6, 6)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.strokePath(path([QPointF(5, 16), QPointF(10, 10), QPointF(14, 14), QPointF(19, 7)]),
                         pen("white", 2.2))
        elif symbol == "refresh":
            p.setPen(stroke)
            p.drawArc(QRectF(4, 4, 16, 16), 40 * 16, 295 * 16)
            p.strokePath(path([QPointF(18.5, 3), QPointF(18.5, 7.5), QPointF(14, 7.5)]), stroke)
        else:
            segments = {"save": [[(12, 3), (12, 15)], [(7, 10), (12, 15), (17, 10)],
                                 [(4, 15), (4, 20), (20, 20), (20, 15)]],
                        "prev": [[(14, 6), (8, 12), (14, 18)]],
                        "next": [[(10, 6), (16, 12), (10, 18)]]}
            for points in segments[symbol]:
                p.strokePath(path([QPointF(*pt) for pt in points]), stroke)
    return QIcon(pix)


def button(name, style="", symbol=None):
    control = QPushButton(name)
    control.setObjectName(style)
    control.setCursor(Qt.CursorShape.PointingHandCursor)
    if symbol:
        control.setIcon(icon(symbol, "white" if style == "primary" else INK))
    return control


class Choice(QComboBox):
    def __init__(self, items, width=0):
        super().__init__()
        self.setMaxVisibleItems(12)
        self.setMinimumWidth(width)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if isinstance(items, dict):
            for key, title in items.items():
                self.addItem(title, key)
        else:
            self.addItems(items)

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            x, y = self.width() - 17, self.height() / 2
            p.strokePath(path([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)]),
                         pen(MUTED, 1.6))

    def wheelEvent(self, event):
        event.ignore()


class Tabs(QFrame):
    def __init__(self, names, current=0, nav=False):
        super().__init__()
        self.group = QButtonGroup(self)
        self.setObjectName("navigation" if nav else "segment")
        layout = box(self, 2, 0 if nav else 3, True)
        for i, name in enumerate(names):
            option = button(name, "nav" if nav else "choice")
            if nav:
                option.setFixedHeight(64)
            option.setCheckable(True)
            self.group.addButton(option, i)
            layout.addWidget(option)
        self.group.button(current).setChecked(True)
        self.setFixedHeight(64 if nav else 36)


class Metric(QFrame):
    def __init__(self, title, color, hint):
        super().__init__()
        self.setObjectName("panel")
        self.setToolTip(hint)
        layout = box(self, 4, 16)
        self.value = text("", 28, INK, True)
        self.change = text("", 12, MUTED)
        self.spark = Spark(color)
        layout.addLayout(row(text("●", 12, color), text(title, 14, MUTED, True), None, gap=6))
        layout.addLayout(row(self.value, None, self.spark, gap=1))
        layout.addWidget(self.change)

    def set(self, values, diff):
        self.value.setText(num(values[-1]) + " %")
        self.spark.values = values
        self.spark.update()
        if diff is None:
            delta = "Начало ряда"
        elif abs(diff) < 0.005:
            delta = "Без изменений за месяц"
        else:
            delta = ("+" if diff > 0 else "") + num(diff) + " п. п. за месяц"
        self.change.setText(delta)


def table():
    view = QTableWidget()
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(34)
    view.setAlternatingRowColors(True)
    view.setShowGrid(False)
    view.setMinimumHeight(115)
    return view


def fill(view, headers, rows):
    view.clearContents()
    view.setColumnCount(len(headers))
    view.setHorizontalHeaderLabels(headers)
    view.setRowCount(len(rows))
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            item = QTableWidgetItem(num(v) if isinstance(v, float) else str(v))
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            view.setItem(i, j, item)
    view.scrollToTop()
