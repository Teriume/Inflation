from datetime import date
from pathlib import Path
from sqlite3 import Connection

from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

INK = "#19272E"
MUTED = "#53636C"
GRID = "#D6DDDE"
CPI = "#BE4529"
RATE = "#006D70"
MONTHS = "янв фев мар апр май июн июл авг сен окт ноя дек".split()


def number(value, digits=2):
    return f"{value:.{digits}f}".replace(".", ",")


def label(month):
    day = date.fromisoformat(month)
    return f"{MONTHS[day.month - 1]} {day.year}"


def style(ax):
    ax.spines[:].set_visible(False)
    ax.tick_params(axis="both", which="both", length=0, pad=8, labelcolor=MUTED, labelsize=10)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def projection(ax, past, forecasts, key, title, color):
    style(ax)
    current = past[-1][key]
    future = [row for row in forecasts if row["target"] == key]
    x = list(range(7))
    mid = [current] + [row["prediction"] for row in future]
    lo = [current] + [row["lower_80"] for row in future]
    hi = [current] + [row["upper_80"] for row in future]
    ax.set_title(title, fontsize=14, fontweight="bold", color=INK, loc="left", pad=16)
    ax.plot(range(-12, 1), [r[key] for r in past], color=color, lw=2.5,
            drawstyle="steps-post" if key == "key_rate" else "default")
    ax.axvline(0, color=MUTED, lw=0.9, ls=":")
    ax.fill_between(x, lo, hi, color=color, alpha=0.12, linewidth=0)
    ax.plot(x, mid, "--", color=color, lw=2, marker="o", ms=4)
    ax.annotate(number(mid[-1]) + "%", (6, mid[-1]), xytext=(8, 0), textcoords="offset points",
                color=color, fontsize=12, fontweight="bold", va="center")
    ax.set_xticks([-12, -6, 0, 6], [label(past[i]["month"]) for i in (0, 6, 12)]
                  + [label(future[-1]["target_month"])])
    ax.set_xlim(-12, 9.6)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))


def draw(db: Connection, output: Path):
    rows = db.execute("SELECT * FROM monthly ORDER BY month").fetchall()
    future = db.execute("SELECT * FROM forecast ORDER BY horizon").fetchall()
    last = rows[-1]
    fig = Figure(figsize=(13, 9), dpi=140, facecolor="white")
    fig.text(0.06, 0.94, "Инфляция и ключевая ставка в России", size=24, weight="bold", color=INK)
    fig.text(0.06, 0.897, f'{label(rows[0]["month"])} — {label(last["month"])}   /   '
             'ИПЦ за 12 месяцев и ставка на конец месяца, %', size=12, color=MUTED)
    ax = fig.add_axes([0.065, 0.548, 0.868, 0.285])
    style(ax)
    x = [date.fromisoformat(r["month"]) for r in rows]
    for key, name, color in (("key_rate", "Ставка", RATE), ("inflation_yoy", "Инфляция", CPI)):
        y = [r[key] for r in rows]
        ax.plot(x, y, color=color, lw=2.3, label=f"{name}   {number(y[-1])}%",
                drawstyle="steps-post" if key == "key_rate" else "default")
        ax.scatter(x[-1], y[-1], s=34, color=color, zorder=3, clip_on=False)
    ax.set_xlim(x[0], x[-1])
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))
    ax.legend(loc="upper left", bbox_to_anchor=(-0.014, 1.09), frameon=False, ncol=2, fontsize=11, labelcolor="linecolor")

    fig.text(0.06, 0.435, "Прогноз на полгода", size=20, weight="bold", color=INK)
    fig.text(0.06, 0.398, "Сплошная линия показывает историю, пунктир — прогноз. "
             "Заливка отражает 80-й процентиль абсолютных ошибок на тесте.", size=11, color=MUTED)
    for left, key, title, color in [
        (0.065, "inflation_yoy", "Инфляция, % год к году", CPI),
        (0.54, "key_rate", "Ключевая ставка, % годовых", RATE),
    ]:
        projection(fig.add_axes([left, 0.13, 0.40, 0.19]), rows[-13:], future, key, title, color)
    fig.text(0.06, 0.035, "Росстат и Банк России   /   Расчёты по месячным индексам цен",
             color=MUTED, size=10)
    fig.text(0.94, 0.035, "Учебная модель   •   ПИКЯП", ha="right", color=MUTED, size=10)
    fig.savefig(output, dpi=140)
