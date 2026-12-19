from PySide6.QtCore import QLocale
from PySide6.QtWidgets import (QAbstractSpinBox, QDialog, QDoubleSpinBox, QFrame, QHeaderView,
                               QProgressBar, QWidget)

from .controls import Choice, Metric, Tabs, box, button, fill, panel, row, table, text
from .data import CATEGORIES, METHODS, TITLES, month, num, pct
from .plots import BLUE, INK, MUTED, ORANGE, PURPLE, TEAL, Plot, Series


def legend(name, color):
    return row(text("●", 13, color), text(name, 13, MUTED), gap=5)


def rule():
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet("background: #e7ebf2;")
    return line


def date_menu(dates):
    menu = Choice({key: month(key) for key in reversed(dates)}, 157)
    menu.setAccessibleName("Отчётный месяц")
    return menu


class Overview(QWidget):
    PERIODS = (12, 36, 60, None)
    CARDS = [
        ("Инфляция за год", BLUE, "inflation_yoy", "inflation_change_pp",
         "Изменение цен к тому же месяцу прошлого года по 12 месячным ИПЦ."),
        ("Ключевая ставка", TEAL, "key_rate", "rate_change_pp",
         "Ставка Банка России на конец месяца, % годовых."),
        ("Инфляция за месяц", ORANGE, "inflation_mom", "mom_change_pp",
         "Изменение цен к предыдущему месяцу."),
        ("Реальная ставка", PURPLE, "real_rate_proxy", "real_change_pp",
         "Оценка по Фишеру с фактической инфляцией за год. Не учитывает ожидания."),
    ]

    def __init__(self, data):
        super().__init__()
        self.data = data
        self.history = data.history
        self.dates = [r["month"] for r in self.history]
        layout = box(self, 17)
        self.period = date_menu(self.dates)
        self.prev, self.next = button("", "arrow", "prev"), button("", "arrow", "next")
        self.prev.setToolTip("Предыдущий месяц")
        self.next.setToolTip("Следующий месяц")
        layout.addLayout(row(text("Инфляция и ключевая ставка", 26, INK, True),
                             None, self.prev, self.period, self.next, gap=7))
        self.cards = [Metric(title, color, hint) for title, color, _, _, hint in self.CARDS]
        top = row(gap=14)
        for card in self.cards:
            top.addWidget(card, 1)
        layout.addLayout(top)
        left, chart = panel()
        self.ranges = Tabs(["1 год", "3 года", "5 лет", "Всё"], 2)
        chart.addLayout(row(text("Динамика, %", 18, INK, True), None, self.ranges))
        chart.addLayout(row(legend("Инфляция за год", BLUE), legend("Ключевая ставка", TEAL), None, gap=22))
        self.plot = Plot(selectable=True)
        self.plot.setAccessibleName("Динамика инфляции и ставки, выбор месяца стрелками и Enter")
        chart.addWidget(self.plot, 1)
        details = button("Как считаем", "link")
        details.clicked.connect(self.formulas)
        chart.addLayout(row(text("Нажмите на график, чтобы выбрать месяц.", 12, MUTED),
                            None, details))

        right, bars = panel(20, 10)
        right.setMinimumWidth(288)
        bars.addWidget(text("Цены по категориям", 18, INK, True))
        self.comparison = text("", 13, MUTED)
        bars.addWidget(self.comparison)
        self.bars = {}
        for key, name, color in [("services_yoy", "Услуги", PURPLE), ("food_yoy", "Продукты", ORANGE),
                                 ("nonfood_yoy", "Непрод. товары", TEAL),
                                 ("inflation_yoy", "Вся корзина", BLUE)]:
            bars.addStretch()
            value = text("", 14, INK, True)
            bars.addLayout(row(text(name, 13), None, value))
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setFixedHeight(9)
            bar.setRange(0, 1000)
            bar.setStyleSheet("QProgressBar {background:#edf1f7; border:none; border-radius:4px;}"
                              f"QProgressBar::chunk {{background:{color}; border-radius:4px;}}")
            bars.addWidget(bar)
            self.bars[key] = (value, bar)
        bars.addStretch()
        bars.addWidget(rule())
        self.spread = text("", 14, INK, True)
        bars.addLayout(row(text("Ставка − инфляция", 13, MUTED), None, self.spread))
        body = row(gap=14)
        body.addWidget(left, 7)
        body.addWidget(right, 3)
        layout.addLayout(body, 1)
        self.prev.clicked.connect(lambda: self.period.setCurrentIndex(self.period.currentIndex() + 1))
        self.next.clicked.connect(lambda: self.period.setCurrentIndex(self.period.currentIndex() - 1))
        self.period.currentIndexChanged.connect(self.render)
        self.ranges.group.idClicked.connect(self.change_range)
        self.plot.picked.connect(lambda i: self.period.setCurrentIndex(len(self.plot.dates) - 1 - i))
        self.render()

    def formulas(self):
        record = self.history[-1 - self.period.currentIndex()]
        dialog = QDialog(self)
        dialog.setWindowTitle("Расчёт показателей")
        dialog.setFixedWidth(540)
        layout = box(dialog, 12, 24)
        layout.addWidget(text(month(record["month"]), 22, INK, True))
        indexes = [index for d, index in self.data.prices["all"] if d <= record["month"]][-12:]
        layout.addWidget(text("Индекс за месяц", 15, BLUE, True))
        layout.addWidget(text(f"ИПЦ {num(indexes[-1])} минус 100 даёт изменение цен за месяц "
                              f"{pct(record['inflation_mom'])}.", wrap=True))
        layout.addWidget(text("Инфляция за год", 15, BLUE, True))
        layout.addWidget(text("Каждый из 12 месячных индексов делим на 100. Из произведения "
                              "коэффициентов вычитаем 1 и умножаем результат на 100.", wrap=True))
        layout.addWidget(text(f"По округлённым ИПЦ получается {pct(record['inflation_yoy'])}. "
                              f"В таблице ЦБ указано {pct(record['official_yoy'])}.", 14, MUTED, wrap=True))
        layout.addWidget(text("Ключевая и реальная ставки", 15, TEAL, True))
        layout.addWidget(text(f"Последнее наблюдение ЦБ в этом месяце — {pct(record['key_rate'])} годовых. "
                              "Сравним ставку с уже измеренной годовой инфляцией по формуле Фишера.", wrap=True))
        layout.addWidget(text(f"100 × ((100 + {num(record['key_rate'])}) / (100 + "
                              f"{num(record['inflation_yoy'])}) − 1) ≈ {pct(record['real_rate_proxy'])}", 15, INK, True))
        layout.addWidget(text("В расчёте используются неокруглённые значения. Оценка не учитывает ожидания будущей инфляции.", 13, MUTED, wrap=True))
        close = button("Закрыть", "primary")
        close.clicked.connect(dialog.accept)
        layout.addLayout(row(None, close))
        dialog.exec()
        dialog.deleteLater()

    def change_range(self, index):
        n = self.PERIODS[index]
        if n and self.period.currentIndex() >= n:
            self.period.setCurrentIndex(0)
        else:
            self.render()

    def render(self):
        back = self.period.currentIndex()
        end = len(self.history) - back
        current = self.history[end - 1]
        self.prev.setEnabled(end > 1)
        self.next.setEnabled(back > 0)
        for card, (_, _, key, delta, _) in zip(self.cards, self.CARDS):
            card.set([r[key] for r in self.history[max(0, end - 18):end]], current[delta])
        self.comparison.setText(month(current["month"]) + "  ·  год к году")
        limit = max(abs(current[k]) for k in self.bars) or 1
        for key, (label, bar) in self.bars.items():
            label.setText(pct(current[key]))
            bar.setValue(round(1000 * abs(current[key]) / limit))
            bar.setInvertedAppearance(current[key] < 0)
        self.spread.setText(num(current["spread_pp"]) + " п. п.")
        n = self.PERIODS[self.ranges.group.checkedId()]
        if n and back >= n:
            self.ranges.group.button(3).setChecked(True)
            n = None
        shown = self.history[-(n or len(self.history)):]
        self.plot.show_data(self.dates[-len(shown):], [
            Series(TITLES[k], color, [r[k] for r in shown])
            for k, color in (("inflation_yoy", BLUE), ("key_rate", TEAL))
        ], selected=len(shown) - 1 - back if back else None)
        self.export = (["Месяц", "Инфляция г/г, %", "Ставка, %", "Инфляция м/м, %", "Реальная ставка, %"],
                       [[r["month"]] + [r[c[2]] for c in self.CARDS] for r in shown])


class Projection(QWidget):
    def __init__(self, data):
        super().__init__()
        self.data = data
        layout = box(self, 14)
        self.target = Choice(TITLES, 178)
        self.method = Choice([], 206)
        self.method.setToolTip("При автовыборе для каждого срока берётся модель с наименьшей ошибкой за 2020–2022 годы.")
        self.horizon = Tabs(["1 мес.", "3 мес.", "6 мес."], 2)
        layout.addLayout(row(text("Прогноз", 26, INK, True), None, self.target, self.method, self.horizon))
        left, chart = panel(18, 8)
        self.caption = text("", 16, INK, True)
        self.plot = Plot()
        chart.addLayout(row(self.caption, None, text("Пунктир — прогноз", 12, MUTED)))
        chart.addWidget(self.plot, 1)
        right, info = panel(19)
        self.label = text("", 14, MUTED, True, True)
        self.point = text("", 30, BLUE, True)
        self.bounds = text("", 14)
        self.error, self.base = text("", 14, INK, True), text("", 13, MUTED)
        for line in (self.label, self.point, self.bounds, rule(), self.error, self.base):
            info.addWidget(line)
        self.verdict = text("", 13, MUTED, wrap=True)
        info.addStretch()
        info.addWidget(self.verdict)
        body = row(gap=14)
        body.addWidget(left, 7)
        body.addWidget(right, 3)
        layout.addLayout(body, 5)
        bottom, sheet = panel(14, 8)
        self.view = table()
        self.view.verticalHeader().setDefaultSectionSize(29)
        self.view.setMinimumHeight(155)
        sheet.addWidget(self.view, 1)
        sheet.addWidget(text("Границы равны прогнозу ± 80-й процентиль абсолютных ошибок на тесте с 2023 года. "
                             "Это ориентир, а не гарантия точности.", 12, MUTED, wrap=True))
        layout.addWidget(bottom, 5)
        self.method.currentIndexChanged.connect(self.render)
        self.horizon.group.idClicked.connect(self.render)
        self.target.currentIndexChanged.connect(self.set_target)
        self.set_target()

    def set_target(self):
        self.method.blockSignals(True)
        self.method.clear()
        for key, name in METHODS.items():
            if (self.target.currentData(), key) in self.data.projections:
                self.method.addItem(name, key)
        self.method.blockSignals(False)
        self.render()

    def render(self):
        target = self.target.currentData()
        n = (1, 3, 6)[self.horizon.group.checkedId()]
        preds = self.data.projections[target, self.method.currentData()][:n]
        past = self.data.history[-13:]
        dates = [r["month"] for r in past] + [r[0] for r in preds]
        values = [r[target] for r in past] + [r[1] for r in preds]
        color = BLUE if target == "inflation_yoy" else TEAL
        limits = [[past[-1][target]] + [r[k] for r in preds] for k in (2, 3)]
        self.plot.show_data(dates, [Series(TITLES[target], color, values)],
                            band=limits, after=len(past) - 1, zero=False)
        self.caption.setText(TITLES[target] + (", %" if color == BLUE else ", % годовых"))
        period, point, low, high, method, mae = preds[-1]
        self.label.setText(month(period) + "  ·  " + METHODS[method])
        self.point.setStyleSheet(f"font-size:30px;font-weight:600;color:{color}")
        self.point.setText(pct(point))
        self.bounds.setText(f"Диапазон    {num(low)} – {pct(high)}")
        self.error.setText(f"Ошибка MAE    {num(mae)} п. п.")
        base = self.data.projections[target, "last"][n - 1][-1]
        self.base.setText(f"Без изменений    {num(base)} п. п.")
        difference = mae - base
        if abs(difference) < 0.005:
            message = "Ошибка совпадает с базовым прогнозом."
        else:
            sign = "ниже" if difference < 0 else "выше"
            message = f"Средняя ошибка на {num(abs(difference))} п. п. {sign}, чем у базового прогноза."
        self.verdict.setText(message)
        headers = ["Месяц", "Прогноз, %", "Нижняя, %", "Верхняя, %", "Метод", "MAE, п. п."]
        rows = [[month(d), v, lo, hi, METHODS[m], err] for d, v, lo, hi, m, err in preds]
        fill(self.view, headers, rows)
        self.view.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.export = ([TITLES[target] + " · месяц", *headers[1:]], rows)


class Calculator(QWidget):
    def __init__(self, data):
        super().__init__()
        self.data = data
        layout = box(self, 16)
        layout.addWidget(text("Калькулятор инфляции", 26, INK, True))
        options, form = panel(20, 11)
        options.setFixedWidth(312)
        self.amount = QDoubleSpinBox()
        self.amount.setLocale(QLocale("ru_RU"))
        self.amount.setRange(0.01, 999_999_999.99)
        self.amount.setSingleStep(1000)
        self.amount.setGroupSeparatorShown(True)
        self.amount.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.amount.setValue(100_000)
        self.amount.setSuffix(" ₽")
        self.category = Choice(CATEGORIES)
        self.dates = [d for d, _ in data.prices["all"] if d >= "1998-01-01"]
        self.start, self.end = date_menu(self.dates), date_menu(self.dates)
        self.start.setCurrentIndex(12)
        for field, name in [(self.amount, "Сумма в начале периода"), (self.category, "Корзина"),
                            (self.start, "На конец месяца"), (self.end, "Сравнить с концом месяца")]:
            form.addWidget(text(name, 13, MUTED, True))
            form.addWidget(field)
            field.setAccessibleName(name)
        form.addStretch()
        form.addWidget(text("Изменения рассчитываются по месячным индексам Росстата. "
                            "Первый месяц задаёт базу сравнения. Доступны периоды с 1998 года.", 13, MUTED, wrap=True))
        self.message = text("", 13, "#AF3828", wrap=True)
        form.addWidget(self.message)
        result, values = panel(22, 12)
        self.cost, self.power = text("", 23, BLUE, True), text("", 23, TEAL, True)
        self.growth = text("", 19, INK, True)
        self.difference = text("", 14, MUTED, wrap=True)
        self.plot = Plot()
        values.addWidget(text("Стоимость той же корзины", 14, MUTED))
        values.addWidget(self.cost)
        values.addWidget(self.difference)
        values.addWidget(rule())
        values.addLayout(row(text("Рост цен за период", 16, INK, True), None, self.growth))
        values.addWidget(self.plot, 1)
        values.addWidget(text("Покупательная способность исходной суммы в ценах первого месяца", 13, MUTED, wrap=True))
        values.addWidget(self.power)
        body = row(options, result, gap=15)
        layout.addLayout(body, 1)
        self.amount.valueChanged.connect(self.render)
        for combo in (self.start, self.end, self.category):
            combo.currentIndexChanged.connect(self.render)
        self.render()

    def render(self):
        amount = self.amount.value()
        idx = [len(self.data.prices["all"]) - 1 - c.currentIndex() for c in (self.start, self.end)]
        try:
            rows = self.data.purchasing_power(*idx, amount, self.category.currentData())
        except ValueError as exc:
            self.message.setText(str(exc))
            self.plot.show_data([], [])
            self.export = None
            for line in (self.cost, self.growth, self.power, self.difference):
                line.setText("—")
            return
        self.message.clear()
        _, growth, cost, power = rows[-1]
        self.cost.setText(num(cost) + " ₽")
        self.power.setText(num(power) + " ₽")
        self.growth.setText(pct(growth))
        self.difference.setText(f"Разница за {len(rows) - 1} мес.   {num(cost - amount)} ₽")
        self.plot.show_data([r[0] for r in rows], [Series("Рост цен", BLUE, [r[1] for r in rows])])
        self.export = ([self.category.currentText() + " · месяц", "Рост цен, %", "Стоимость корзины, ₽",
                        "Покупательная способность, ₽"], rows)


class Tables(QWidget):
    def __init__(self, data):
        super().__init__()
        self.data = data
        layout = box(self, 15)
        self.view = table()
        self.section = Choice(["Показатели", "Категории цен", "Связь с лагом", "Ошибки прогнозов"], 202)
        self.year = Choice(["Все годы"] + sorted({r["month"][:4] for r in data.history}, reverse=True), 120)
        self.note = text("", 13, MUTED, wrap=True)
        layout.addLayout(row(text("Данные и расчёты", 26, INK, True), None, self.section, self.year))
        card, grid = panel(16)
        grid.addWidget(self.view, 1)
        grid.addWidget(self.note)
        layout.addWidget(card, 1)
        self.section.currentIndexChanged.connect(self.render)
        self.year.currentIndexChanged.connect(self.render)
        self.render()

    def render(self):
        index = self.section.currentIndex()
        self.year.setVisible(index < 2)
        if index < 2:
            years = [r for r in reversed(self.data.history)
                     if not self.year.currentIndex() or r["month"].startswith(self.year.currentText())]
            if index == 0:
                header = ["Месяц", "За месяц, %", "С нач. года, %", "За год, %", "Год ЦБ, %", "Ставка, %", "Реальная, %"]
                keys = ["inflation_mom", "inflation_ytd", "inflation_yoy", "official_yoy", "key_rate", "real_rate_proxy"]
                note = "Годовая инфляция получена из округлённых индексов. Столбец «Год ЦБ» содержит контрольное значение Банка России."
            else:
                header = ["Месяц", "Продукты", "Непрод. товары", "Услуги", "Вся корзина"]
                keys = ["food_yoy", "nonfood_yoy", "services_yoy", "inflation_yoy"]
                note = "Изменение за 12 месяцев, %. Для всей корзины использован общий ИПЦ Росстата."
            rows = [[month(r["month"])] + [r[k] for k in keys] for r in years]
        elif index == 2:
            header = ["Лаг, мес.", "Число пар", "Корреляция"]
            rows = [[h, n, num(c, 4)] for h, n, c in self.data.lags]
            note = "Корреляция Пирсона между ставкой и годовой инфляцией через указанное число месяцев. Связь не доказывает причинность."
        else:
            header = ["Показатель", "Срок, мес.", "Метод", "Прогнозов", "MAE", "RMSE", "Смещение"]
            rows = [[TITLES[r[1]], r[2], METHODS[r[3]], *r[4:]] for r in self.data.scores]
            note = "Тест с 2023 года. MAE — средняя абсолютная ошибка, RMSE — среднеквадратичная. Смещение — средняя разность прогноза и факта. Все ошибки в п. п."
        fill(self.view, header, rows)
        for j in (0, 2):
            mode = QHeaderView.ResizeMode.ResizeToContents if index == 3 else QHeaderView.ResizeMode.Stretch
            self.view.horizontalHeader().setSectionResizeMode(j, mode)
        self.note.setText(note)
        self.export = (header, self.data.lags if index == 2 else rows)
