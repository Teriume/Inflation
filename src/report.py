import json
from pathlib import Path
from sqlite3 import Connection

from .chart import label, number
from .forecast import TARGETS

NAMES = {
    "inflation_yoy": "Инфляция", "key_rate": "Ставка",
    "last": "Без изменений", "seasonal": "Сезонная медиана",
    "trend": "Затухающий тренд", "ridge": "Ridge",
}


def times(n):
    ending = "раза" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "раз"
    return f"{n} {ending}"


def interval(row):
    return f'{number(row["lower_80"])}–{number(row["upper_80"])}'


def write(db: Connection, output: Path, inputs: Path) -> str:
    sources = json.loads((inputs / "sources.json").read_text(encoding="utf-8"))
    links = {k: v["url"] for k, v in sources["files"].items()}
    history = db.execute("SELECT * FROM monthly ORDER BY month").fetchall()
    now, previous = history[-1], history[-13]
    period = label(now["month"])
    reference = db.execute("SELECT official_yoy FROM validation ORDER BY month DESC LIMIT 1").fetchone()[0]
    worst = db.execute("SELECT max(abs_error_pp) FROM validation").fetchone()[0]
    corr = dict(db.execute("SELECT lag_months, correlation FROM lag_correlations"))
    counts = db.execute("SELECT sum(hikes), sum(cuts), sum(unchanged) FROM annual").fetchone()
    future = {(r["target"], r["horizon"]): r for r in db.execute("SELECT * FROM forecast")}
    scores = {
        (r["target"], r["horizon"], r["model"]): r["mae"]
        for r in db.execute("SELECT * FROM metrics WHERE sample = 'test'")
    }
    summary = (f'{period.capitalize()} · Инфляция за год {number(now["inflation_yoy"])}%, '
               f'ключевая ставка {number(now["key_rate"])}% годовых.')
    lines = [
        "# Инфляция и ключевая ставка в России", "", f"**{summary}**", "",
        f'За месяц цены изменились на {number(now["inflation_mom"])}%, '
        f'с начала года — на {number(now["inflation_ytd"])}%. '
        f'Годом ранее инфляция составляла {number(previous["inflation_yoy"])}%, '
        f'а ставка — {number(previous["key_rate"])}% годовых.', "",
        "![История и прогноз на шесть месяцев](overview.png)", "",
        "## Как менялись цены", "",
        "| Показатель | Год назад, % | Последний месяц, % | Изменение, п. п. |",
        "|:--|--:|--:|--:|",
    ]
    for key, name in (("food_yoy", "Продукты"), ("nonfood_yoy", "Непродовольственные товары"),
                      ("services_yoy", "Услуги"), ("inflation_yoy", "Вся корзина")):
        change = now[key] - previous[key]
        lines.append(f"| {name}, г/г | {number(previous[key])} | {number(now[key])} | {number(change)} |")
    lines += [
        "", "Для всей корзины использован общий ИПЦ Росстата. У групп разные веса, "
        "поэтому усреднение трёх темпов роста дало бы другой результат.", "",
        f'Разница между ставкой и годовой инфляцией составляет {number(now["spread_pp"])} п. п. '
        f'По формуле Фишера `100 × ((100 + ставка) / (100 + инфляция) − 1)` '
        f'получается {number(now["real_rate_proxy"])}%. Это ретроспективное сопоставление '
        'текущей ставки с уже состоявшимся ростом цен. Оно не учитывает ожидания.', "",
        "## Связь между ставкой и инфляцией", "",
        'При сравнении соседних месяцев ставка на конец месяца росла '
        f'{times(counts[0])}, снижалась {times(counts[1])} и оставалась прежней {times(counts[2])}. '
        'Внутри одного месяца могло быть несколько решений.', "",
        f'Корреляция ставки с инфляцией того же месяца равна {number(corr[0], 3)}, '
        f'с инфляцией через 12 месяцев — {number(corr[12], 3)}, '
        f'через 18 месяцев — {number(corr[18], 3)}. '
        'ЦБ сам реагирует на рост цен, а на оба ряда влияют внешние события. '
        'По этим корреляциям нельзя определить причинный эффект повышения ставки. '
        '[Все лаги и число пар](lag_correlations.csv).', "",
        "## Прогноз по последнему известному ИПЦ", "",
        "| Месяц | Инфляция г/г, % | Диапазон, % | Ставка, % годовых | Диапазон, % |",
        "|:--|--:|--:|--:|--:|",
    ]
    for h in range(1, 7):
        a, b = (future[target, h] for target in TARGETS)
        lines.append(f'| {label(a["target_month"])} | {number(a["prediction"])} | {interval(a)} '
                     f'| {number(b["prediction"])} | {interval(b)} |')
    lines += [
        "", "Для каждого горизонта ширина полосы по обе стороны от прогноза равна 80-му процентилю "
        "абсолютной ошибки на тесте. Диапазон показывает масштаб прошлых ошибок. "
        "Вероятность попадания будущего значения в эти границы не гарантирована. "
        "Модель ставки даёт непрерывную оценку, решения совета директоров могут отличаться.", "",
        "## Проверка на истории", "",
        "Каждый месяц модели получали только известную к этому месяцу часть ряда. На этой "
        "истории строились прогнозы на 1–6 месяцев вперёд. Для каждого срока мы выбрали метод "
        "с минимальной средней абсолютной ошибкой (MAE) за 2020–2022 годы. Затем проверили эти методы на новых данных. "
        "Первый тестовый прогноз построен по данным на декабрь 2022 года. Прогнозы, которые пересекают границу "
        "между периодами отбора и теста, исключены.", "",
        "В таблице приведены ошибки на тесте в процентных пунктах. Чем меньше MAE, тем лучше.",
        "", "| Показатель | Месяцев вперёд | Выбранный метод | MAE | Без изменений | "
        "Лучший на тесте | Его MAE |", "|:--|--:|:--|--:|--:|:--|--:|",
    ]
    for target in TARGETS:
        for h in (1, 3, 6):
            model = future[target, h]["model"]
            best, winner = min((v, m) for (k, n, m), v in scores.items() if (k, n) == (target, h))
            lines.append(f"| {NAMES[target]} | {h} | {NAMES[model]} | {number(scores[target, h, model])} "
                         f'| {number(scores[target, h, "last"])} | {NAMES[winner]} | {number(best)} |')
    lines.append("")
    for target in TARGETS:
        model = future[target, 6]["model"]
        gap = scores[target, 6, model] - scores[target, 6, "last"]
        comparison = "выше" if gap > 0 else "ниже"
        if abs(gap) >= 0.005:
            lines.append(f'**{NAMES[target]} на полгода вперёд.** У модели {NAMES[model]} '
                         f'средняя ошибка на {number(abs(gap))} п. п. {comparison}, чем у прогноза '
                         'без изменений.\n')
    lines += [
        "Рейтинг на тесте приведён для сравнения. При выборе метода по тем же данным "
        "мы получили бы слишком оптимистичную оценку качества. "
        "[Все MAE, RMSE и средние ошибки](metrics.csv).", "",
        "### Модели", "",
        "- Базовый прогноз сохраняет последнее значение показателя.",
        "- Ridge оценивает изменение показателя на каждом горизонте. Признаки включают "
        "ставку, годовую инфляцию, их изменения за месяц и квартал, месячный рост цен и "
        "рост цен за месяцы, которые выйдут из годового окна. Стандартизация выполняется "
        "по обучающим данным. Коэффициент L2-регуляризации равен 30.",
        "- Сезонная модель заменяет выбывающие месячные темпы роста цен медианами "
        "тех же календарных месяцев за пять лет.",
        "- Тренд ставки продолжает её среднее месячное изменение за квартал. "
        "Каждый следующий шаг составляет 70% предыдущего.", "",
        "## Данные и сверка", "",
        f'Данные получены {sources["as_of"]}. Период анализа — {label(history[0]["month"])} '
        f'— {period} ({len(history)} мес.). Дата в начале месяца обозначает '
        'отчётный период. ИПЦ становится известен уже после его окончания. В проверке '
        'использована текущая версия рядов без реконструкции прежних публикаций.', "",
        f'- [Росстат, индексы потребительских цен]({links["cpi.csv"]}). '
        'Из индекса к предыдущему месяцу вычитается 100. Для годового роста перемножаются '
        '12 последовательных индексов, делённых на 100, затем из произведения вычитается '
        'единица и результат умножается на 100.',
        f'- [Банк России, ежедневная ключевая ставка]({links["rates.csv"]}). '
        'Для каждого месяца взято последнее наблюдение. Более свежие дни без месячного ИПЦ '
        'в расчёт прогноза не входят.',
        f'- [Банк России, контрольный ряд]({links["official.csv"]}). Ставки совпали во всех месяцах. '
        f'Последняя опубликованная инфляция равна {number(reference)}%, '
        f'расчётная — {number(now["inflation_yoy"])}%. Максимальное расхождение за период '
        f'составило {number(worst, 4)} п. п. Оно согласуется с округлением месячных индексов. '
        '[Помесячная сверка](validation.csv).', "",
    ]
    output.write_text("\n".join(lines), encoding="utf-8")
    return summary
