"""Registre diari de símptomes i estil de vida (< 30 s) amb suport de SQLite."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

import streamlit as st

from src.contacts import ROLE_ICONS, list_professionals, phone_link
from src.db import DEFAULT_DB_PATH, get_connection
from src.report import REPORT_DAYS, build_report_pdf
from src.weather import today_local
from src.predictions import update_and_predict, get_prediction

WELLBEING_OPTIONS: dict[str, float] = {
    "😫 Molt malament": 1.0,
    "😕 Baix": 2.5,
    "🌥️ Regular": 4.0,
    "😐 Normal": 5.0,
    "🙂 Bastant bé": 6.5,
    "😊 Bé": 8.0,
    "✨ Genial": 9.5,
}

FATIGUE_OPTIONS: dict[str, float] = {
    "⚡ Cap": 1.0,
    "🙂 Lleu": 3.0,
    "🥱 Moderada": 5.5,
    "😩 Alta": 8.0,
    "🪫 Esgotat/da": 9.5,
}

SLEEP_OPTIONS: dict[str, float] = {
    "🦉 < 5h": 4.5,
    "😴 5–6h": 5.5,
    "🛌 6–7h": 6.5,
    "🌙 7–8h": 7.5,
    "✨ 8h+": 8.5,
}

STRESS_OPTIONS: dict[str, float] = {
    "😌 Tranquil/·la": 1.0,
    "🙂 Baix": 3.0,
    "😐 Mitjà": 5.5,
    "😰 Alt": 8.0,
    "🔥 Desbordat/da": 9.5,
}

EXERCISE_OPTIONS: dict[str, float | None] = {
    "🛋️ 0 min": 0.0,
    "🚶 15 min": 15.0,
    "🚴 30 min": 30.0,
    "🏃 60 min": 60.0,
    "💪 Més": None,
}


def _closest_label(
    options: dict[str, float], value: float | None, default_label: str
) -> str:
    """Retorna l'etiqueta d'opció el valor numèric de la qual és més proper a `value`."""
    if value is None:
        return default_label
    return min(options, key=lambda label: abs(options[label] - value))


WEEKDAYS_CA = ["dilluns", "dimarts", "dimecres", "dijous", "divendres", "dissabte", "diumenge"]
MONTHS_CA = [
    "de gener", "de febrer", "de març", "d'abril", "de maig", "de juny",
    "de juliol", "d'agost", "de setembre", "d'octubre", "de novembre", "de desembre",
]


def catalan_date(day: date) -> str:
    """date(2026, 12, 12) -> 'dissabte 12 de desembre'."""
    return f"{WEEKDAYS_CA[day.weekday()]} {day.day} {MONTHS_CA[day.month - 1]}"


def _exercise_label(minutes: float | None) -> str:
    """'🚶 15 min' if it matches an option, otherwise the minutes written by the person."""
    for label, value in EXERCISE_OPTIONS.items():
        if value is not None and value == minutes:
            return label
    return f"💪 {minutes:.0f} min" if minutes is not None else ""


def save_daily_log(
    db_path: Path | str,
    log_date: date | str,
    wellbeing: float,
    fatigue: float,
    sleep_hours: float,
    stress: float,
    exercise: float,
) -> None:
    """Insereix o actualitza una entrada de registre diari a SQLite."""
    date_str = log_date.isoformat() if isinstance(log_date, date) else str(log_date)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO daily_logs (
                date, wellbeing, fatigue, sleep_hours, stress, exercise
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(date) DO UPDATE SET
                wellbeing = excluded.wellbeing,
                fatigue = excluded.fatigue,
                sleep_hours = excluded.sleep_hours,
                stress = excluded.stress,
                exercise = excluded.exercise
            """,
            (
                date_str,
                float(wellbeing),
                float(fatigue),
                float(sleep_hours),
                float(stress),
                float(exercise),
            ),
        )
        conn.commit()

def get_daily_log(db_path: Path | str, log_date: date | str) -> dict[str, Any] | None:
    """Obté una única fila de registre diari com a diccionari, o None si no s'ha registrat."""
    date_str = log_date.isoformat() if isinstance(log_date, date) else str(log_date)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM daily_logs WHERE date = ?", (date_str,)
        ).fetchone()
    return dict(row) if row is not None else None


def get_recent_logs(db_path: Path | str, limit: int = 7) -> list[dict[str, Any]]:
    """Retorna els registres diaris més recents ordenats del més nou al més antic."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM daily_logs ORDER BY date DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


def compute_streak(db_path: Path | str, reference_date: date | None = None) -> int:
    """Compta els dies consecutius registrats fins avui (o ahir si avui encara no s'ha registrat)."""
    ref = reference_date or date.today()
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT date FROM daily_logs").fetchall()
    logged_dates = {date.fromisoformat(row["date"]) for row in rows}

    if ref in logged_dates:
        cursor = ref
    elif (ref - timedelta(days=1)) in logged_dates:
        cursor = ref - timedelta(days=1)
    else:
        return 0

    streak = 0
    while cursor in logged_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def has_sustained_low_wellbeing(
    db_path: Path | str = DEFAULT_DB_PATH,
    days: int = 3,
    threshold: float = 3.5,
    reference_date: date | None = None,
) -> bool:
    """True if the last `days` calendar days in a row are all logged with
    wellbeing <= `threshold`.

    The days are counted on the calendar, not by entry: logging on Monday,
    Thursday and Sunday is not "3 days in a row". Like the streak, the run
    ends today, or yesterday if today is not logged yet, so an old bad week
    does not keep the alert on forever.
    """
    ref = reference_date or today_local()
    first = ref - timedelta(days=days)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT date, wellbeing FROM daily_logs WHERE date BETWEEN ? AND ?",
            (first.isoformat(), ref.isoformat()),
        ).fetchall()
    wellbeing_by_day = {row["date"]: float(row["wellbeing"]) for row in rows}

    last_day = ref if ref.isoformat() in wellbeing_by_day else ref - timedelta(days=1)
    for offset in range(days):
        day = (last_day - timedelta(days=offset)).isoformat()
        if day not in wellbeing_by_day or wellbeing_by_day[day] > threshold:
            return False
    return True


# Who the alert points to: the challenge asks the app to "warn and refer to the
# clinical team" when a worsening lasts more than a pseudo-relapse (> 24 h).
CLINICAL_ROLES = ("Neuròleg/oga", "Infermer/a d'EM")


@st.dialog("🚨 Avís de benestar baix sostingut")
def clinician_alert_dialog() -> None:
    """Red pop-up after 3+ days in a row with low wellbeing, with the
    neurologist / MS nurse contacts from the Professionals tab."""
    st.error(
        "Has registrat **3 dies seguits amb un benestar baix**.\n\n"
        "Aquesta aplicació no fa diagnòstics ni substitueix valoracions mèdiques. "
        "Si aquest empitjorament es manté o notes símptomes nous, "
        "et recomanem **consultar el teu neuròleg/a o equip clínic**."
    )
    clinical_team = [p for p in list_professionals() if p["role"] in CLINICAL_ROLES]
    if clinical_team:
        st.markdown("**El teu equip clínic**")
        for professional in clinical_team:
            with st.container(border=True):
                icon = ROLE_ICONS.get(professional["role"], "👤")
                st.markdown(f"{icon} **{professional['name']}** · {professional['role']}")
                # On a phone, tapping the number starts the call.
                links = []
                if professional["phone"]:
                    links.append(
                        f"📞 [{professional['phone']}]({phone_link(professional['phone'])})"
                    )
                if professional["email"]:
                    links.append(f"✉️ [{professional['email']}](mailto:{professional['email']})")
                if links:
                    st.markdown(" · ".join(links))
    else:
        st.info(
            "Encara no tens guardat el contacte del teu neuròleg/a ni de la infermera d'EM. "
            "Afegeix-los a la pestanya **🩺 Professionals** i apareixeran aquí."
        )

    # A file with the last days, to attach to an e-mail to the clinical team.
    st.markdown("**Envia el teu registre al teu equip**")
    today = today_local()
    st.download_button(
        "⬇️ Descarrega l'informe per al metge (PDF)",
        data=build_report_pdf(REPORT_DAYS, today),
        file_name=f"informe_benestar_{today.isoformat()}.pdf",
        mime="application/pdf",
        on_click="ignore",  # keep the pop-up open after downloading
        width="stretch",
    )
    st.caption(
        f"Una pàgina amb un resum, un gràfic dels últims {REPORT_DAYS} dies i el detall "
        "de l'última setmana. Pots adjuntar-lo en un correu al teu equip."
    )

    if st.button("Entesos", type="primary", width="stretch"):
        st.rerun()


def render_daily_log_tab(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Mostra el formulari de registre diari i el feedback de ratxa."""
    today = today_local()
    streak = compute_streak(db_path, today)

    col_title, col_streak = st.columns([5, 3])
    with col_title:
        st.subheader("Registre diari")
    with col_streak:
        st.metric("Ratxa", f"🔥 {streak} {'dia' if streak == 1 else 'dies'}")

    selected_date = today
    existing = get_daily_log(db_path, selected_date)
    st.caption(f"📅 Avui, {catalan_date(today)}")
    if has_sustained_low_wellbeing(db_path):
        st.error(
            "🚨 **Benestar baix sostingut (3+ dies):** et recomanem comentar "
            "aquesta evolució amb el teu equip mèdic o neuròleg/a."
        )
    if existing:
        st.success("✓ Ja has registrat avui. Si vols, pots corregir-ho i tornar a desar.")

    previous_prediction = get_prediction(
        selected_date, db_path
    )

    if existing and previous_prediction:
        pred = float(previous_prediction["predicted_score"])
        actual = float(existing["wellbeing"])
        pred_label = _closest_label(WELLBEING_OPTIONS, pred, "😐 Normal")
        actual_label = _closest_label(WELLBEING_OPTIONS, actual, "😐 Normal")

        if pred_label == actual_label:
            st.info(
                f"🎯 La predicció per avui era **{pred_label}**, "
                "i coincideix amb el teu benestar percebut."
            )
        else:
            st.info(
                f"La predicció per avui era **{pred_label}** "
                f"vs. el teu benestar percebut **{actual_label}**."
            )

    date_key = selected_date.isoformat()
    wellbeing_help = (
        "**Guia de nivells (escala interna 0–10):**\n\n"
        "- 😫 **Molt malament:** símptomes intensos\n"
        "- 😕 **Baix:** costa fer el dia\n"
        "- 🌥️ **Regular:** molèsties moderades\n"
        "- 😐 **Normal:** dia estable\n"
        "- 🙂 **Bastant bé:** còmode\n"
        "- 😊 **Bé:** energia bona\n"
        "- ✨ **Genial:** dia òptim"
    )
    with st.container(border=True):
        st.html(
            """
            <style>
            [data-testid="stSlider"] [data-baseweb="slider"] > div > div {
                background: linear-gradient(90deg, #fca5a5 0%, #fde68a 50%, #86efac 100%) !important;
                height: 8px !important;
                border-radius: 999px !important;
            }
            [data-testid="stSlider"] [data-baseweb="slider"] [role="slider"] {
                background-color: #334155 !important;
                border: 2px solid #ffffff !important;
                box-shadow: 0 1px 3px rgba(0, 0, 0, 0.25) !important;
            }
            </style>
            """
        )
        wellbeing_label = st.select_slider(
            "Benestar general avui",
            options=list(WELLBEING_OPTIONS),
            value=_closest_label(
                WELLBEING_OPTIONS,
                existing["wellbeing"] if existing else None,
                "🙂 Bastant bé",
            ),
            help=wellbeing_help,
            key=f"wellbeing_{date_key}",
        )
        fatigue_label = st.pills(
            "Nivell de fatiga",
            list(FATIGUE_OPTIONS),
            default=_closest_label(
                FATIGUE_OPTIONS,
                existing["fatigue"] if existing else None,
                "🙂 Lleu",
            ),
            required=True,
            key=f"fatigue_{date_key}",
        )
        sleep_label = st.pills(
            "Son d'ahir a la nit",
            list(SLEEP_OPTIONS),
            default=_closest_label(
                SLEEP_OPTIONS,
                existing["sleep_hours"] if existing else None,
                "🌙 7–8h",
            ),
            required=True,
            key=f"sleep_{date_key}",
        )
        stress_label = st.pills(
            "Nivell d'estrès",
            list(STRESS_OPTIONS),
            default=_closest_label(
                STRESS_OPTIONS,
                existing["stress"] if existing else None,
                "🙂 Baix",
            ),
            required=True,
            key=f"stress_{date_key}",
        )

        previous_exercise = float(existing["exercise"]) if existing else 15.0

        default_exercise = next(
            (
                label
                for label, value in EXERCISE_OPTIONS.items()
                if value == previous_exercise
            ),
            "💪 Més",
        )

        exercise_label = st.pills(
            "Exercici físic avui",
            list(EXERCISE_OPTIONS),
            default=default_exercise,
            required=True,
            key=f"exercise_{date_key}",
        )

        exercise_minutes = EXERCISE_OPTIONS[exercise_label]

        if exercise_minutes is None:
            exercise_minutes = st.number_input(
                "Quants minuts d'exercici?",
                min_value=0,
                max_value=1440,
                value=int(previous_exercise) if default_exercise == "💪 Més" else 90,
                step=5,
                key=f"custom_exercise_{date_key}",
            )

        submitted = st.button(
            "Desa el registre diari",
            type="primary",
            width="stretch",
            key=f"save_{date_key}",
        )

    if submitted:
        save_daily_log(
            db_path=db_path,
            log_date=selected_date,
            wellbeing=WELLBEING_OPTIONS[wellbeing_label],
            fatigue=FATIGUE_OPTIONS[fatigue_label],
            sleep_hours=SLEEP_OPTIONS[sleep_label],
            stress=STRESS_OPTIONS[stress_label],
            exercise=float(exercise_minutes),
        )

        try:
            update_and_predict(db_path)

        except Exception as exc:
            st.error(
                f"Registre desat, però no s'ha pogut "
                f"actualitzar la predicció: {exc}"
            )
            return

        st.success(
            f"Registre desat per al {selected_date.isoformat()}!"
        )

        if has_sustained_low_wellbeing(db_path):
            st.session_state["show_clinician_alert"] = True
        else:
            st.session_state["show_prediction_after_save"] = True
        st.rerun()


@st.dialog("📅 Últims registres", width="large")
def recent_logs_dialog(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """The last 5 saved logs (by entry, so a missed day is simply skipped)."""
    recent = get_recent_logs(db_path, limit=5)
    if not recent:
        st.caption("Encara no hi ha cap registre.")
    else:
        st.dataframe(
            [
                {
                    "Data": date.fromisoformat(row["date"]).strftime("%d/%m/%Y"),
                    "Benestar": _closest_label(WELLBEING_OPTIONS, row["wellbeing"], ""),
                    "Fatiga": _closest_label(FATIGUE_OPTIONS, row["fatigue"], ""),
                    "Son": _closest_label(SLEEP_OPTIONS, row["sleep_hours"], ""),
                    "Estrès": _closest_label(STRESS_OPTIONS, row["stress"], ""),
                    "Exercici": _exercise_label(row["exercise"]),
                }
                for row in recent
            ],
            use_container_width=True,
            hide_index=True,
        )

