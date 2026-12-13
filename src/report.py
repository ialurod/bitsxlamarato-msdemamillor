"""One-page PDF report of the last 30 days, for the patient to send to their doctor.

Made with matplotlib only (already a dependency): text, a chart and two
small tables drawn on an A4 figure and saved as PDF.
"""

from __future__ import annotations

import io
from datetime import date, timedelta
from pathlib import Path

from matplotlib.figure import Figure

from src.db import DEFAULT_DB_PATH, get_connection

# 30 days: the window neurologists use to tell a new relapse from the previous
# episode, and enough normal days to compare the bad ones with.
REPORT_DAYS = 30
LOW_WELLBEING = 3.5  # same threshold as the clinician alert
DETAIL_DAYS = 7

TEAL = "#2F7A78"
RED = "#C0392B"
GREY = "#5F6B6A"

# (column in daily_logs, label for the doctor)
MEASURES = (
    ("wellbeing", "Benestar (0-10)"),
    ("fatigue", "Fatiga (0-10)"),
    ("sleep_hours", "Son (h)"),
    ("stress", "Estrès (0-10)"),
)


def report_days(db_path: Path | str, days: int, today: date) -> list[dict]:
    """One dict per calendar day, oldest first. Values are None on days
    without a log, so gaps stay visible instead of being hidden."""
    first = today - timedelta(days=days - 1)
    span = (first.isoformat(), today.isoformat())
    with get_connection(db_path) as conn:
        logs = conn.execute("SELECT * FROM daily_logs WHERE date BETWEEN ? AND ?", span).fetchall()
        weather = conn.execute(
            "SELECT date, temp_max FROM weather_cache WHERE date BETWEEN ? AND ?", span
        ).fetchall()
    log_by_day = {row["date"]: dict(row) for row in logs}
    temp_by_day = {row["date"]: row["temp_max"] for row in weather}

    result = []
    for offset in range(days):
        day = first + timedelta(days=offset)
        log = log_by_day.get(day.isoformat(), {})
        result.append(
            {
                "date": day,
                "wellbeing": log.get("wellbeing"),
                "fatigue": log.get("fatigue"),
                "sleep_hours": log.get("sleep_hours"),
                "stress": log.get("stress"),
                "exercise": log.get("exercise"),
                "temp_max": temp_by_day.get(day.isoformat()),
            }
        )
    return result


def low_streak(days: list[dict]) -> int:
    """How many days in a row, up to the last logged day, have low wellbeing."""
    logged = [d for d in days if d["wellbeing"] is not None]
    if not logged:
        return 0
    # Like the alert: the run must end today, or yesterday if today is not logged.
    if logged[-1]["date"] < days[-1]["date"] - timedelta(days=1):
        return 0
    streak = 0
    expected = logged[-1]["date"]
    for d in reversed(logged):
        if d["date"] != expected or d["wellbeing"] > LOW_WELLBEING:
            break
        streak += 1
        expected -= timedelta(days=1)
    return streak


def mean(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None


def summary(days: list[dict]) -> dict:
    """Means before and during the low period, to compare them side by side.
    Without a low period, the last 7 days are compared with the rest."""
    streak = low_streak(days)
    recent = streak if streak else DETAIL_DAYS
    # Index of the last logged day, so "the last N days" ends there.
    last = max((i for i, d in enumerate(days) if d["wellbeing"] is not None), default=len(days) - 1)
    split = last + 1 - recent
    before, during = days[:split], days[split : last + 1]
    return {
        "streak": streak,
        "streak_start": days[split]["date"] if streak else None,
        "recent_days": recent,
        "logged": sum(d["wellbeing"] is not None for d in days),
        "before": {key: mean([d[key] for d in before]) for key, _ in MEASURES},
        "recent": {key: mean([d[key] for d in during]) for key, _ in MEASURES},
        "recent_temp": [d["temp_max"] for d in during if d["temp_max"] is not None],
    }


def fmt(value: float | None, decimals: int = 1) -> str:
    """Decimal comma, as the doctor would write it. A dash if there is no data."""
    if value is None:
        return "-"
    return f"{value:.{decimals}f}".replace(".", ",")


def short(day: date) -> str:
    return day.strftime("%d/%m")


def draw_header(fig: Figure, days: list[dict], info: dict, today: date) -> None:
    period = f"{days[0]['date']:%d/%m/%Y} – {days[-1]['date']:%d/%m/%Y}"
    fig.text(0.08, 0.955, f"Informe de benestar · últims {len(days)} dies",
             fontsize=18, fontweight="bold", color=TEAL)
    fig.text(0.08, 0.932, f"Registre diari fet pel pacient amb l'app Horitzó · {period}",
             fontsize=10)
    fig.text(0.08, 0.914,
             "Dades autoinformades (escales 0-10). Informe orientatiu: no és un diagnòstic "
             "ni substitueix la valoració clínica.",
             fontsize=8.5, color=GREY, style="italic")

    if info["streak"]:
        headline = (
            f"{info['streak']} dies seguits amb benestar baix (≤ {fmt(LOW_WELLBEING)} / 10), "
            f"des del {info['streak_start']:%d/%m/%Y}."
        )
        colour = RED
    else:
        headline = "Cap període de benestar baix sostingut en aquests dies."
        colour = TEAL
    fig.text(0.08, 0.878, headline, fontsize=12, fontweight="bold", color=colour)
    lines = [f"Dies registrats: {info['logged']} de {len(days)}."]
    if info["recent_temp"]:
        lines.append(
            f"Temperatura màxima en aquests {info['recent_days']} dies: "
            f"{fmt(min(info['recent_temp']), 0)}–{fmt(max(info['recent_temp']), 0)} °C."
        )
    fig.text(0.08, 0.855, "   ".join(lines), fontsize=10)


def draw_comparison(fig: Figure, info: dict) -> None:
    """Small table: mean of each measure before vs. during the recent days."""
    ax = fig.add_axes((0.08, 0.725, 0.84, 0.11))
    ax.axis("off")
    recent_label = (
        f"Últims {info['recent_days']} dies" if info["streak"] else f"Últims {DETAIL_DAYS} dies"
    )
    rows = [[label, fmt(info["before"][key]), fmt(info["recent"][key])] for key, label in MEASURES]
    table = ax.table(
        cellText=rows,
        colLabels=["Mitjana", "Dies anteriors", recent_label],
        loc="center",
        cellLoc="center",
        colWidths=(0.4, 0.3, 0.3),
    )
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    table.scale(1, 1.35)
    for (row, col), cell in table.get_celld().items():
        cell.set_edgecolor("#D5E3E1")
        if row == 0:
            cell.set_facecolor("#E3F0EE")
            cell.set_text_props(fontweight="bold")
        if col == 2 and row > 0 and info["streak"]:
            cell.set_text_props(color=RED, fontweight="bold")


def draw_charts(fig: Figure, days: list[dict]) -> None:
    x = list(range(len(days)))
    nan = float("nan")
    wellbeing = [d["wellbeing"] if d["wellbeing"] is not None else nan for d in days]
    fatigue = [d["fatigue"] if d["fatigue"] is not None else nan for d in days]
    temps = [d["temp_max"] if d["temp_max"] is not None else nan for d in days]
    ticks = x[::3] if x[-1] in x[::3] else x[::3] + [x[-1]]

    ax = fig.add_axes((0.08, 0.43, 0.84, 0.25))
    ax.set_title("Evolució diària", loc="left", fontsize=11, fontweight="bold")
    ax.axhspan(0, LOW_WELLBEING, color=RED, alpha=0.07, lw=0)
    ax.plot(x, wellbeing, color=TEAL, lw=2.2, marker="o", ms=3.5,
            label="Benestar (més alt = millor)")
    ax.plot(x, fatigue, color="#C98A2B", lw=1.5, ls="--", label="Fatiga (més alt = pitjor)")
    low = [(i, w) for i, w in zip(x, wellbeing) if w == w and w <= LOW_WELLBEING]
    if low:
        ax.scatter(*zip(*low), color=RED, s=40, zorder=3, label=f"Benestar baix (≤ {fmt(LOW_WELLBEING)})")
    ax.set_ylim(0, 10)
    ax.set_xlim(-0.5, len(days) - 0.5)
    ax.set_xticks(ticks, [""] * len(ticks))
    ax.grid(axis="y", color="#E6EEED")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower left", fontsize=8, frameon=False, ncols=3)

    # Not sharex: shared axes also share tick labels, and only this one shows dates.
    ax_temp = fig.add_axes((0.08, 0.335, 0.84, 0.075))
    ax_temp.bar(x, temps, color="#E8A87C", width=0.7)
    ax_temp.set_xlim(-0.5, len(days) - 0.5)
    ax_temp.set_ylabel("T. màx\n(°C)", fontsize=8)
    ax_temp.set_xticks(ticks, [short(days[i]["date"]) for i in ticks], fontsize=8)
    ax_temp.tick_params(axis="y", labelsize=7)
    ax_temp.spines[["top", "right"]].set_visible(False)


def draw_detail(fig: Figure, days: list[dict]) -> None:
    ax = fig.add_axes((0.08, 0.075, 0.84, 0.2))
    ax.axis("off")
    ax.set_title(f"Detall dels últims {DETAIL_DAYS} dies", loc="left", fontsize=11, fontweight="bold")
    recent = days[-DETAIL_DAYS:]
    rows = [
        [
            f"{d['date']:%d/%m}",
            fmt(d["wellbeing"]),
            fmt(d["fatigue"]),
            fmt(d["sleep_hours"]),
            fmt(d["stress"]),
            fmt(d["exercise"], 0),
            fmt(d["temp_max"]),
        ]
        for d in recent
    ]
    table = ax.table(
        cellText=rows,
        colLabels=["Dia", "Benestar", "Fatiga", "Son (h)", "Estrès", "Exerc. (min)", "T. màx (°C)"],
        loc="upper center",
        cellLoc="center",
    )
    table.auto_set_font_size(False)
    table.set_fontsize(9.5)
    table.scale(1, 1.45)
    for (row, col), cell in table.get_celld().items():
        cell.set_edgecolor("#D5E3E1")
        if row == 0:
            cell.set_facecolor("#E3F0EE")
            cell.set_text_props(fontweight="bold")
        elif col == 1:
            value = recent[row - 1]["wellbeing"]
            if value is not None and value <= LOW_WELLBEING:
                cell.set_facecolor("#F9E0DD")
                cell.set_text_props(color=RED, fontweight="bold")


def build_report_pdf(
    days: int = REPORT_DAYS,
    today: date | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> bytes:
    """The PDF file as bytes, ready for st.download_button."""
    today = today or date.today()
    rows = report_days(db_path, days, today)
    info = summary(rows)

    # Figure (not pyplot): no global state, safe inside Streamlit.
    fig = Figure(figsize=(8.27, 11.69))  # A4 in inches
    draw_header(fig, rows, info, today)
    draw_comparison(fig, info)
    draw_charts(fig, rows)
    draw_detail(fig, rows)
    fig.text(0.08, 0.03, f"Generat el {today:%d/%m/%Y} amb Horitzó · #bitsxlaMarató 2026",
             fontsize=8, color=GREY)

    buffer = io.BytesIO()
    fig.savefig(buffer, format="pdf")
    return buffer.getvalue()
