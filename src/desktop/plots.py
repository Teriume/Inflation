import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .data import month, num

BLUE, TEAL, ORANGE, PURPLE = "#345BF4", "#008C80", "#DE791E", "#8156D7"
INK, MUTED, BORDER = "#17233B", "#61718B", "#E1E6EF"
ALIGN = Qt.AlignmentFlag


def pen(color, width):
    return QPen(QColor(color), width, Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def path(points):
    curve = QPainterPath(points[0])
    for p in points[1:]:
        curve.lineTo(p)
    return curve


def font(painter, size, bold=False):
    f = painter.font()
    f.setPixelSize(size)
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    painter.setFont(f)


def shade(p, points, bottom, color):
    fill = path(points)
    fill.lineTo(points[-1].x(), bottom)
    fill.lineTo(points[0].x(), bottom)
    gradient = QLinearGradient(0, min(pt.y() for pt in points), 0, bottom)
    tint = QColor(color)
    tint.setAlpha(32)
    gradient.setColorAt(0, tint)
    tint.setAlpha(2)
    gradient.setColorAt(1, tint)
    p.fillPath(fill, gradient)


class Spark(QWidget):
    def __init__(self, color):
        super().__init__()
        self.values = []
        self.color = color
        self.setFixedSize(72, 35)

    def paintEvent(self, event):
        if len(self.values) < 2:
            return
        low, high = min(self.values), max(self.values)
        pts = [QPointF(2 + 68 * i / (len(self.values) - 1),
                       29 - 24 * (v - low) / (high - low) if low != high else 17)
               for i, v in enumerate(self.values)]
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            shade(p, pts, 34, self.color)
            p.strokePath(path(pts), pen(self.color, 1.8))


@dataclass
class Series:
    name: str
    color: str
    values: list


def scale(values, zero):
    low, high = min(values), max(values)
    if zero:
        low, high = min(low, 0), max(high, 0)
    if low == high:
        low, high = low - 1, high + 1
    raw = (high - low) / 5
    mag = 10 ** math.floor(math.log10(raw))
    step = next(n * mag for n in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if n * mag >= raw)
    start, stop = math.floor(low / step), math.ceil(high / step)
    return [i * step for i in range(start, stop + 1)]


class Plot(QWidget):
    picked = Signal(int)

    def __init__(self, selectable=False):
        super().__init__()
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMinimumSize(310, 165)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.dates, self.lines = [], []
        self.hover = self.selected = None
        self.selectable = selectable
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def show_data(self, dates, lines, *, after=None, band=None, selected=None, zero=True):
        self.dates, self.lines = dates, lines
        self.after, self.band, self.zero = after, band, zero
        self.selected = selected
        self.hover = None
        self.update()

    def area(self):
        return QRectF(52, 18, self.width() - 85, self.height() - 52)

    def index(self, pointer):
        rect = self.area()
        if self.dates and rect.adjusted(-6, -6, 6, 6).contains(pointer):
            return min(len(self.dates) - 1, max(0, round(
                (pointer.x() - rect.left()) * (len(self.dates) - 1) / rect.width())))

    def mouseMoveEvent(self, event):
        self.hover = self.index(event.position())
        self.update()

    def mousePressEvent(self, event):
        i = self.index(event.position())
        if self.selectable and i is not None and event.button() == Qt.MouseButton.LeftButton:
            self.picked.emit(i)

    def leaveEvent(self, event):
        self.hover = None
        self.update()

    def keyPressEvent(self, event):
        if self.dates and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            i = self.hover if self.hover is not None else self.selected
            i = len(self.dates) - 1 if i is None else i
            step = 1 if event.key() == Qt.Key.Key_Right else -1
            self.hover = min(len(self.dates) - 1, max(0, i + step))
            self.update()
        elif self.hover is not None and self.selectable and event.key() == Qt.Key.Key_Return:
            self.picked.emit(self.hover)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        if not self.lines or len(self.dates) < 2:
            return
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect, last = self.area(), len(self.dates) - 1
            values = [v for series in self.lines for v in series.values]
            if self.band:
                values.extend(self.band[0] + self.band[1])
            ticks = scale(values, self.zero)
            x = lambda i: rect.left() + rect.width() * i / last
            y = lambda v: rect.bottom() - rect.height() * (v - ticks[0]) / (ticks[-1] - ticks[0])
            font(p, 12)
            if self.after is not None:
                p.fillRect(QRectF(x(self.after), rect.top(), rect.right() - x(self.after),
                                  rect.height()), QColor("#F6F8FD"))
            digits = 3 if ticks[1] - ticks[0] < 0.01 else 2
            for v in ticks:
                p.setPen(pen("#E9EDF4", 1))
                p.drawLine(QPointF(x(0), y(v)), QPointF(x(last), y(v)))
                p.setPen(QColor(MUTED))
                label = num(v, digits).rstrip("0").rstrip(",")
                p.drawText(QRectF(0, y(v) - 10, 41, 20), ALIGN.AlignRight | ALIGN.AlignVCenter, label)
            n = min(last, max(2, int(rect.width() / 81)))
            for j in range(n + 1):
                i = round(j * last / n)
                p.drawText(QRectF(x(i) - 34, rect.bottom() + 10, 68, 20),
                           ALIGN.AlignCenter, month(self.dates[i], True))
            if self.band:
                lower, upper = self.band
                polygon = [QPointF(x(i + self.after), y(v)) for i, v in enumerate(upper)]
                polygon += [QPointF(x(i + self.after), y(v)) for i, v in reversed(list(enumerate(lower)))]
                color = QColor(self.lines[0].color)
                color.setAlpha(38)
                p.fillPath(path(polygon), color)
                p.setPen(pen("#BCC7DA", 1))
                p.drawLine(QPointF(x(self.after), rect.top()), QPointF(x(self.after), rect.bottom()))
            for line in self.lines:
                pts = [QPointF(x(i), y(v)) for i, v in enumerate(line.values)]
                end = last if self.after is None else self.after
                if len(self.lines) == 1 or self.selectable:
                    shade(p, pts[:end + 1], rect.bottom(), line.color)
                stroke = pen(line.color, 2.6)
                p.strokePath(path(pts[:end + 1]), stroke)
                if self.after is not None:
                    stroke.setDashPattern([3, 3])
                    p.strokePath(path(pts[end:]), stroke)
                p.setPen(pen("#FFFFFF", 1.8))
                p.setBrush(QColor(line.color))
                for pt in pts[end:]:
                    p.drawEllipse(pt, 4.5, 4.5)
            i = self.selected if self.hover is None else self.hover
            if i is not None:
                p.setPen(pen("#ABB8CD", 1))
                p.drawLine(QPointF(x(i), rect.top()), QPointF(x(i), rect.bottom()))
                for s in self.lines:
                    p.setPen(pen("white", 2))
                    p.setBrush(QColor(s.color))
                    p.drawEllipse(QPointF(x(i), y(s.values[i])), 5, 5)
            if self.hover is not None:
                self.tooltip(p, x(i), i)

    def tooltip(self, p, anchor, i):
        rows = [(line.name, num(line.values[i]) + " %") for line in self.lines]
        if self.band and i > self.after:
            lo, hi = self.band
            k = i - self.after
            rows.append(("Диапазон", num(lo[k]) + " – " + num(hi[k]) + " %"))
        w = min(265, self.width() - 20)
        left = anchor + 12 if anchor + w + 16 <= self.width() else anchor - w - 12
        left = max(4, left)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#182844"))
        p.drawRoundedRect(QRectF(left, 9, w, 46 + 22 * len(rows)), 10, 10)
        p.setPen(QColor("white"))
        font(p, 13, True)
        title = month(self.dates[i])
        if self.after is not None and i > self.after:
            title += "  ·  прогноз"
        p.drawText(QPointF(left + 15, 33), title)
        for j, (name, value) in enumerate(rows):
            font(p, 12)
            p.setPen(QColor("#CED7ED"))
            p.drawText(QPointF(left + 15, 56 + 22 * j), name)
            font(p, 12, True)
            p.setPen(QColor("white"))
            p.drawText(QRectF(left + 5, 41 + 22 * j, w - 20, 21),
                       ALIGN.AlignRight | ALIGN.AlignVCenter, value)
