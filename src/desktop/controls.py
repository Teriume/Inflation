from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .data import num
from .plots import CPI, INK, MUTED, path, pen

STYLE = """
QWidget { color: #19272e; font-size: 14px; }
QWidget#root, QDialog, QMessageBox { background: white; }
QFrame#top { background: #f7f8f6; border-bottom: 1px solid #d6ddde; }
QFrame#panel { background: white; border: 0; }
QFrame#summary { background: #f1f5f4; border-top: 1px solid #c7d4d3; }
QPushButton, QComboBox, QDoubleSpinBox {
    background: white; border: 1px solid #bdc9ca; border-radius: 4px;
    padding: 0 11px; min-height: 32px; font-size: 13px; font-weight: 500;
}
QPushButton:hover, QComboBox:hover, QDoubleSpinBox:focus {
    background: #f1f5f4; border-color: #54777b;
}
QPushButton:pressed { background: #dae6e5; }
QPushButton:disabled { color: #a4adae; border-color: #e2e7e7; }
QPushButton#primary { background: #20363f; color: white; border: none; padding: 0 15px; min-height: 34px; }
QPushButton#primary:hover { background: #13565a; }
QPushButton#primary::menu-indicator { image: none; width: 0px; }
QPushButton#nav { background: transparent; color: #41525b; border: none; border-radius: 0;
    border-bottom: 3px solid transparent; padding: 3px 11px 0; font-size: 14px; font-weight: 500; }
QPushButton#nav:checked { color: #19272e; border-bottom-color: #be4529; font-weight: 600; }
QPushButton#nav:hover { color: #9c371e; }
QPushButton#choice { background: white; color: #455660; min-height: 27px;
    border: 1px solid transparent; border-radius: 3px; padding: 0 9px; font-size: 13px; }
QPushButton#choice:hover { background: #edf2f2; }
QPushButton#choice:checked { background: #e2edec; color: #104e50; font-weight: 600; }
QPushButton#link { background: transparent; padding: 0; min-height: 24px; border: 0;
    color: #006468; font-size: 13px; font-weight: 600; }
QPushButton#link:hover { color: #133e42; text-decoration: underline; }
QPushButton#arrow { padding: 0; min-width: 32px; }
QComboBox { padding-right: 28px; }
QComboBox::drop-down { border: none; width: 0; }
QComboBox QAbstractItemView, QMenu { background: white; color: #19272e; padding: 4px;
    selection-background-color: #dcebe9; selection-color: #16484d; border: 1px solid #c3cdce; }
QComboBox QAbstractItemView::item { min-height: 26px; }
QMenu::item { padding: 8px 15px; }
QMenu::item:selected { background: #e6efee; color: #123b3f; }
QTableWidget { background: white; border: none; alternate-background-color: #f6f8f8;
    selection-background-color: #dcebe9; selection-color: #19272e; }
QTableWidget::item { padding: 1px 9px; border: 0; }
QHeaderView::section { border: none; border-bottom: 1px solid #abbcbc;
    background: #eaf0ef; padding: 8px 9px; font-size: 13px; color: #35494b; font-weight: 600; }
QToolTip { color: white; background: #20363f; padding: 6px; border: 0; }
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


def heading(value, size=29):
    label = text(value)
    label.setStyleSheet(f"font-family: Georgia, 'Times New Roman', serif; font-size: {size}px; color: {INK};")
    return label


def icon(symbol, color=INK):
    pix = QPixmap(72, 72)
    pix.fill(Qt.GlobalColor.transparent)
    with QPainter(pix) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(3, 3)
        stroke = pen(color, 1.8)
        if symbol == "logo":
            for x, h in ((1, 10), (9, 21), (17, 15)):
                p.fillRect(QRectF(x, 23 - h, 5.5, h), QColor(CPI))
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
        layout = box(self, 2, 0, True)
        for i, name in enumerate(names):
            option = button(name, "nav" if nav else "choice")
            if nav:
                option.setFixedHeight(58)
            option.setCheckable(True)
            self.group.addButton(option, i)
            layout.addWidget(option)
        self.group.button(current).setChecked(True)
        self.setFixedHeight(58 if nav else 30)


class Metric(QWidget):
    def __init__(self, title, color, hint):
        super().__init__()
        self.setToolTip(hint)
        layout = box(self, 2)
        swatch = QFrame()
        swatch.setFixedSize(21, 3)
        swatch.setStyleSheet(f"background: {color};")
        layout.addLayout(row(swatch, text(title, 14, INK, True), None, gap=8))
        self.value = text("", 34, INK, True)
        self.change = text("", 13, MUTED)
        layout.addWidget(self.value)
        layout.addWidget(self.change)

    def set(self, value, diff):
        self.value.setText(num(value) + " %")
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


def fill(view, headers, rows, *, precision=None, left=(0,)):
    precision = precision or {}
    view.clearContents()
    view.setColumnCount(len(headers))
    view.setHorizontalHeaderLabels(headers)

    def alignment(index):
        side = Qt.AlignmentFlag.AlignLeft if index in left else Qt.AlignmentFlag.AlignRight
        return side | Qt.AlignmentFlag.AlignVCenter

    for j in range(len(headers)):
        view.horizontalHeaderItem(j).setTextAlignment(alignment(j))
    view.setRowCount(len(rows))
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            item = QTableWidgetItem(num(v, precision.get(j, 2)) if isinstance(v, float) else str(v))
            item.setTextAlignment(alignment(j))
            view.setItem(i, j, item)
    view.scrollToTop()
