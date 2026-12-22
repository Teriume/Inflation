from PySide6.QtCore import QLocale, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QAbstractSpinBox, QDialog, QDoubleSpinBox, QFrame, QHeaderView, QWidget

from .. import cbr
from .controls import Choice, Metric, Tabs, box, button, fill, heading, panel, row, table, text
from .data import CATEGORIES, METHODS, TITLES, month, num, pct
from .plots import BORDER, CPI, INK, MUTED, RATE, Plot, PriceBar, Series


def rule(vertical=False, color=BORDER):
    line = QFrame()
    if vertical:
        line.setFixedWidth(1)
    else:
        line.setFixedHeight(1)
    line.setStyleSheet(f"background: {color};")
    return line


def summary_field(title, size=19):
    layout = box(gap=2)
    layout.addWidget(text(title, 13, MUTED))
    value = text("", size, INK, True)
    layout.addWidget(value)
    return layout, value


def date_menu(dates):
    menu = Choice({key: month(key) for key in reversed(dates)}, 157)
    menu.setAccessibleName("Отчётный месяц")
    return menu


class Overview(QWidget):
    PERIODS = (12, 36, 60, None)
    SERIES = [
        ("Инфляция за год", CPI, "inflation_yoy", "inflation_change_pp",
         "Рост цен за 12 месяцев по месячным индексам Росстата."),
        ("Ключевая ставка", RATE, "key_rate", "rate_change_pp",
         "Ставка Банка России на конец месяца, % годовых."),
    ]

    def __init__(self, data):
        super().__init__()
        self.data = data
        self.history = data.history
        self.dates = [r["month"] for r in self.history]
        layout = box(self, 15)
        self.period = date_menu(self.dates)
        self.prev, self.next = button("", "arrow", "prev"), button("", "arrow", "next")
        for arrow, name in [(self.prev, "Предыдущий месяц"), (self.next, "Следующий месяц")]:
            arrow.setToolTip(name)
            arrow.setAccessibleName(name)
        layout.addLayout(row(heading("Инфляция и ключевая ставка"),
                             None, self.prev, self.period, self.next, gap=6))
        layout.addWidget(rule(color="#879699"))

        chart = box(gap=10)
        self.cards = [Metric(title, color, hint) for title, color, _, _, hint in self.SERIES]
        self.ranges = Tabs(["1 год", "3 года", "5 лет", "Всё"], 2)
        top = row(gap=14)
        for card in self.cards:
            top.addWidget(card, 1)
        top.addWidget(self.ranges, 0, Qt.AlignmentFlag.AlignTop)
        chart.addLayout(top)
        self.plot = Plot(selectable=True)
        self.plot.setAccessibleName("Динамика инфляции и ставки, выбор месяца стрелками и Enter")
        chart.addWidget(self.plot, 1)
        details = button("Как считаем", "link")
        details.clicked.connect(self.formulas)
        chart.addLayout(row(text("Выберите месяц на графике или в календаре.", 13, MUTED),
                            None, details))

        side = box(gap=8)
        side.addWidget(text("Изменение цен за год", 18, INK, True))
        self.bars = {}
        for key, name in [("services_yoy", "Услуги"), ("food_yoy", "Продукты"),
                          ("nonfood_yoy", "Непродовольственные товары")]:
            side.addStretch(1)
            value = text("", 14, INK, True)
            side.addLayout(row(text(name, 14), None, value))
            bar = PriceBar(name)
            side.addWidget(bar)
            self.bars[key] = (value, bar)
        side.addStretch(2)
        side.addWidget(rule())
        side.addStretch(1)
        self.extra = {}
        for key, title, hint in [
            ("inflation_mom", "Инфляция за месяц", "Изменение цен к предыдущему месяцу."),
            ("real_rate_proxy", "Реальная ставка", "Оценка по Фишеру с фактической инфляцией за год."),
            ("spread_pp", "Ставка минус инфляция", "Разница в процентных пунктах."),
        ]:
            label = text(title, 14)
            label.setToolTip(hint)
            value = text("", 15, INK, True)
            side.addLayout(row(label, None, value))
            self.extra[key] = value
            side.addStretch(1)
        body = row(gap=25)
        body.addLayout(chart, 7)
        body.addWidget(rule(vertical=True))
        body.addLayout(side, 3)
        layout.addLayout(body, 1)

        strip = QFrame()
        strip.setObjectName("summary")
        compare = box(strip, 14, 14, True)
        compare.setContentsMargins(20, 13, 20, 13)
        self.compare_month = text("", 13, MUTED)
        label = box(gap=3)
        label.addWidget(text("Инфляция за год", 15, INK, True))
        label.addWidget(self.compare_month)
        compare.addLayout(label, 1)
        self.compare_values = {}
        for key, title in [("inflation_yoy", "Расчёт по ИПЦ"), ("official_yoy", "Данные ЦБ"),
                           ("inflation_diff_pp", "Расчёт минус ЦБ")]:
            field, self.compare_values[key] = summary_field(title)
            compare.addLayout(field, 1)
        self.compare = button("Сверка по месяцам", "link")
        compare.addWidget(self.compare)
        layout.addWidget(strip)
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
        layout.addWidget(text("Индекс за месяц", 15, CPI, True))
        layout.addWidget(text(f"ИПЦ {num(indexes[-1])} минус 100 даёт изменение цен за месяц "
                              f"{pct(record['inflation_mom'])}.", wrap=True))
        layout.addWidget(text("Инфляция за год", 15, CPI, True))
        layout.addWidget(text("Каждый из 12 месячных индексов делим на 100. Из произведения "
                              "коэффициентов вычитаем 1 и умножаем результат на 100.", wrap=True))
        layout.addWidget(text(f"По округлённым ИПЦ получается {pct(record['inflation_yoy'])}. "
                              f"В таблице ЦБ указано {pct(record['official_yoy'])}.", 14, MUTED, wrap=True))
        layout.addWidget(text("Ключевая и реальная ставки", 15, RATE, True))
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
        for card, (_, _, key, delta, _) in zip(self.cards, self.SERIES):
            card.set(current[key], current[delta])
        values = [0] + [current[k] for k in self.bars]
        for key, (label, bar) in self.bars.items():
            label.setText(pct(current[key]))
            bar.set_values(current[key], min(values), max(values))
        for key, value in self.extra.items():
            value.setText(num(current[key]) + (" п. п." if key == "spread_pp" else " %"))
        for key, delta in [("inflation_mom", "mom_change_pp"), ("real_rate_proxy", "real_change_pp")]:
            self.extra[key].setToolTip("Изменение за месяц  " + num(current[delta]) + " п. п.")
        self.compare_month.setText(month(current["month"]))
        self.compare_values["inflation_yoy"].setText(num(current["inflation_yoy"], 4) + " %")
        self.compare_values["official_yoy"].setText(pct(current["official_yoy"]))
        self.compare_values["inflation_diff_pp"].setText(num(current["inflation_diff_pp"], 4) + " п. п.")
        n = self.PERIODS[self.ranges.group.checkedId()]
        if n and back >= n:
            self.ranges.group.button(3).setChecked(True)
            n = None
        shown = self.history[-(n or len(self.history)):]
        self.plot.show_data(self.dates[-len(shown):], [
            Series(title, color, [r[key] for r in shown], stepped=key == "key_rate")
            for title, color, key, _, _ in self.SERIES
        ], selected=len(shown) - 1 - back if back else None)
        keys = ["inflation_yoy", "key_rate", "inflation_mom", "real_rate_proxy"]
        self.export = (["Месяц", "Инфляция г/г, %", "Ставка, %", "Инфляция м/м, %", "Реальная ставка, %"],
                       [[r["month"]] + [r[k] for k in keys] for r in shown])


class Projection(QWidget):
    def __init__(self, data):
        super().__init__()
        self.data = data
        layout = box(self, 14)
        self.target = Choice(TITLES, 178)
        self.method = Choice([], 206)
        self.method.setToolTip("При автовыборе для каждого срока берётся модель с наименьшей ошибкой за 2020–2022 годы.")
        self.horizon = Tabs(["1 мес.", "3 мес.", "6 мес."], 2)
        layout.addLayout(row(heading("Прогноз"), None, self.target, self.method, self.horizon))
        layout.addWidget(rule(color="#879699"))
        left, chart = panel(0, 8)
        self.caption = text("", 16, INK, True)
        self.plot = Plot()
        chart.addLayout(row(self.caption, None, text("Пунктир — прогноз", 12, MUTED)))
        chart.addWidget(self.plot, 1)
        right, info = panel(0, 8)
        self.label = text("", 14, MUTED, True, True)
        self.point = text("", 30, CPI, True)
        self.bounds = text("", 14)
        self.error, self.base = text("", 14, INK, True), text("", 13, MUTED)
        for line in (self.label, self.point, self.bounds, rule(), self.error, self.base):
            info.addWidget(line)
        self.verdict = text("", 13, MUTED, wrap=True)
        info.addStretch()
        info.addWidget(self.verdict)
        body = row(gap=24)
        body.addWidget(left, 7)
        body.addWidget(rule(vertical=True))
        body.addWidget(right, 3)
        layout.addLayout(body, 5)
        bottom, sheet = panel(0, 8)
        self.view = table()
        self.view.verticalHeader().setDefaultSectionSize(31)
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
        color = CPI if target == "inflation_yoy" else RATE
        limits = [[past[-1][target]] + [r[k] for r in preds] for k in (2, 3)]
        self.plot.show_data(dates, [Series(TITLES[target], color, values, stepped=target == "key_rate")],
                            band=limits, after=len(past) - 1, zero=False)
        self.caption.setText(TITLES[target] + (", %" if color == CPI else ", % годовых"))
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
        fill(self.view, headers, rows, left=(0, 4))
        self.view.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.export = ([TITLES[target] + " · месяц", *headers[1:]], rows)


class Calculator(QWidget):
    def __init__(self, data):
        super().__init__()
        self.data = data
        layout = box(self, 16)
        layout.addWidget(heading("Калькулятор инфляции"))
        layout.addWidget(rule(color="#879699"))
        options, form = panel(0, 9)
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
        result, values = panel(0, 10)
        self.cost, self.power = text("", 23, CPI, True), text("", 23, RATE, True)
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
        body = row(options, rule(vertical=True), result, gap=28)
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
        self.plot.show_data([r[0] for r in rows], [Series("Рост цен", CPI, [r[1] for r in rows])])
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
        layout.addLayout(row(heading("Данные и расчёты"), None, self.section, self.year))
        card, grid = panel(0)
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
                header = ["Месяц", "За месяц, %", "С нач. года, %", "За год, %", "За год (ЦБ), %", "Ставка, %", "Реальная, %"]
                keys = ["inflation_mom", "inflation_ytd", "inflation_yoy", "official_yoy", "key_rate", "real_rate_proxy"]
                note = "Годовая инфляция получена из округлённых индексов. Столбец «За год (ЦБ)» содержит контрольное значение Банка России."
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
        fill(self.view, header, rows, left=(0, 2) if index == 3 else (0,))
        for j in (0, 2):
            mode = QHeaderView.ResizeMode.ResizeToContents if index == 3 else QHeaderView.ResizeMode.Stretch
            self.view.horizontalHeader().setSectionResizeMode(j, mode)
        self.note.setText(note)
        self.export = (header, self.data.lags if index == 2 else rows)


class Comparison(QWidget):
    HEADERS = ["Месяц", "Инфляция по ИПЦ, %", "Инфляция ЦБ, %", "Разница по инфляции, п. п.",
               "Ставка на конец месяца, %", "Ставка ЦБ, %", "Разница по ставке, п. п."]
    KEYS = ("inflation_yoy", "official_yoy", "inflation_diff_pp",
            "key_rate", "official_rate", "rate_diff_pp")

    def __init__(self, data):
        super().__init__()
        self.data = data
        layout = box(self, 14)
        years = sorted({r["month"][:4] for r in data.history}, reverse=True)
        self.year = Choice(["Все годы", *years], 124)
        self.year.setAccessibleName("Год сверки")
        source = button("Таблица на сайте ЦБ", "link")
        source.setToolTip(cbr.reference_url(data.as_of))
        source.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(cbr.reference_url(data.as_of))))
        layout.addLayout(row(heading("Сверка с Банком России"), None, source, self.year, gap=22))
        layout.addWidget(rule(color="#879699"))
        summary = row(gap=18)
        self.stats = []
        for title in ("Совпадения по ставке", "Инфляция, среднее расхождение",
                      "Инфляция, наибольшее расхождение"):
            field, value = summary_field(title)
            self.stats.append(value)
            summary.addLayout(field, 1)
        layout.addLayout(summary)
        self.view = table()
        self.view.setAccessibleName("Сравнение годовой инфляции и ключевой ставки с данными ЦБ")
        layout.addWidget(self.view, 1)
        layout.addWidget(text(
            "Разница равна расчёту минус значение ЦБ. Среднее и максимум считаем по модулю. "
            "Годовая инфляция может немного отличаться из-за округления месячных индексов Росстата.",
            13, MUTED, wrap=True))
        self.year.currentIndexChanged.connect(self.render)
        self.render()

    def render(self):
        year = self.year.currentText() if self.year.currentIndex() else ""
        records = [r for r in reversed(self.data.history) if r["month"].startswith(year)]
        matches = sum(r["rate_diff_pp"] == 0 for r in records)
        avg = sum(r["abs_error_pp"] for r in records) / len(records)
        worst = max(records, key=lambda r: r["abs_error_pp"])
        self.stats[0].setText(f"{matches} из {len(records)} мес.")
        self.stats[1].setText(num(avg, 4) + " п. п.")
        self.stats[2].setText(num(worst["abs_error_pp"], 4) + " п. п.  ·  " + month(worst["month"]).lower())
        self.dates = [r["month"] for r in records]
        rows = [[month(r["month"]), *(r[k] for k in self.KEYS)] for r in records]
        headers = ["Месяц", "Инфляция\nпо ИПЦ, %", "Инфляция\nЦБ, %", "Разница,\nп. п.",
                   "Ставка на конец\nмесяца, %", "Ставка\nЦБ, %", "Разница,\nп. п."]
        fill(self.view, headers, rows, precision={1: 4, 3: 4})
        self.view.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.view.clearSelection()
        self.export = (self.HEADERS, rows)

    def select_month(self, iso):
        self.year.setCurrentIndex(0)
        index = self.dates.index(iso)
        self.view.selectRow(index)
        self.view.scrollToItem(self.view.item(index, 0), self.view.ScrollHint.PositionAtCenter)
