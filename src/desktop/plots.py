import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .data import month, num

CPI, RATE = "#BE4529", "#006D70"
INK, MUTED, BORDER = "#19272E", "#53636C", "#D6DDDE"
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


def time_ticks(dates, width):
    """На длинном графике отмечаем границы лет, на коротком — месяцы."""
    last = len(dates) - 1
    slots = max(2, int(width / 87))
    if last < 24:
        n = min(last, slots)
        indices = [round(j * last / n) for j in range(n + 1)]
        return [(i, month(dates[i], True)) for i in indices]
    years = [(i, d[:4]) for i, d in enumerate(dates) if d[5:7] == "01"]
    stride = max(1, math.ceil(len(years) / slots))
    return years[::-stride][::-1]


@dataclass
class Series:
    name: str
    color: str
    values: list
    stepped: bool = False


class PriceBar(QWidget):
    """Единая шкала для всех категорий. Снижение цен идёт влево от нуля."""
    def __init__(self, title):
        super().__init__()
        self.setAccessibleName(title)
        self.setFixedHeight(7)
        self.set_values(0, 0, 1)

    def set_values(self, value, low, high):
        self.value, self.low, self.high = value, low, high
        self.setAccessibleDescription(num(value) + " %")
        self.update()

    def paintEvent(self, event):
        scale = self.width() / (self.high - self.low or 1)
        zero = -self.low * scale
        end = zero + self.value * scale
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor("#F0E9E5"))
            p.fillRect(QRectF(min(zero, end), 0, abs(end - zero), self.height()), QColor(CPI))
            if self.low < 0:
                p.fillRect(QRectF(zero, 0, 1, self.height()), QColor(INK))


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
        self.setMinimumSize(290, 145)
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
        return QRectF(49, 16, self.width() - 84, self.height() - 50)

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
                                  rect.height()), QColor("#F7F8F7"))
            digits = 3 if ticks[1] - ticks[0] < 0.01 else 2
            for v in ticks:
                p.setPen(pen("#BAC5C7" if v == 0 else "#E1E6E6", 1))
                p.drawLine(QPointF(x(0), y(v)), QPointF(x(last), y(v)))
                p.setPen(QColor(MUTED))
                label = num(v, digits).rstrip("0").rstrip(",") + (" %" if v == ticks[-1] else "")
                p.drawText(QRectF(0, y(v) - 10, 42, 20), ALIGN.AlignRight | ALIGN.AlignVCenter, label)
            for i, label in time_ticks(self.dates, rect.width()):
                p.setPen(pen(BORDER, 1))
                p.drawLine(QPointF(x(i), rect.bottom()), QPointF(x(i), rect.bottom() + 5))
                p.setPen(QColor(MUTED))
                p.drawText(QRectF(x(i) - 34, rect.bottom() + 9, 68, 20), ALIGN.AlignCenter, label)
            if self.band:
                lower, upper = self.band
                polygon = [QPointF(x(i + self.after), y(v)) for i, v in enumerate(upper)]
                polygon += [QPointF(x(i + self.after), y(v)) for i, v in reversed(list(enumerate(lower)))]
                color = QColor(self.lines[0].color)
                color.setAlpha(38)
                p.fillPath(path(polygon), color)
                p.setPen(pen("#B8C6C7", 1))
                p.drawLine(QPointF(x(self.after), rect.top()), QPointF(x(self.after), rect.bottom()))
            for line in self.lines:
                pts = [QPointF(x(i), y(v)) for i, v in enumerate(line.values)]
                end = last if self.after is None else self.after
                history = pts[:end + 1]
                if line.stepped:
                    history = [pts[0]]
                    for a, b in zip(pts, pts[1:end + 1]):
                        history.extend((QPointF(b.x(), a.y()), b))
                stroke = pen(line.color, 2.4)
                p.strokePath(path(history), stroke)
                if self.after is not None:
                    stroke.setDashPattern([3, 3])
                    p.strokePath(path(pts[end:]), stroke)
                p.setPen(pen("#FFFFFF", 1.8))
                p.setBrush(QColor(line.color))
                for pt in pts[end:]:
                    p.drawEllipse(pt, 4.5, 4.5)
            i = self.selected if self.hover is None else self.hover
            if i is not None:
                p.setPen(pen("#859599", 1))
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
        p.setBrush(QColor(INK))
        p.drawRoundedRect(QRectF(left, 9, w, 46 + 22 * len(rows)), 3, 3)
        p.setPen(QColor("white"))
        font(p, 13, True)
        title = month(self.dates[i])
        if self.after is not None and i > self.after:
            title += "  ·  прогноз"
        p.drawText(QPointF(left + 15, 33), title)
        for j, (name, value) in enumerate(rows):
            font(p, 12)
            p.setPen(QColor("#D1DFE0"))
            p.drawText(QPointF(left + 15, 56 + 22 * j), name)
            font(p, 12, True)
            p.setPen(QColor("white"))
            p.drawText(QRectF(left + 5, 41 + 22 * j, w - 20, 21),
                       ALIGN.AlignRight | ALIGN.AlignVCenter, value)
