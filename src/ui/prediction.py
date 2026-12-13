"""Vista de predicció de benestar per a demà i factors principals."""

from __future__ import annotations

import html
import json
from datetime import timedelta
from pathlib import Path

import altair as alt
import streamlit as st

from src.db import DEFAULT_DB_PATH, get_connection
from src.features import FEATURE_NAMES, FEATURE_STDS
from src.model import PRIOR_MEANS
from src.predictions import get_prediction, get_prediction_history
from src.ui.daily_log import WELLBEING_OPTIONS, _closest_label, get_daily_log
from src.weather import get_weather_for, today_local

FEATURE_META_CA: dict[str, tuple[str, str]] = {
    "wellbeing": ("🙂", "Benestar d'avui"),
    "fatigue": ("🥱", "Fatiga"),
    "sleep_hours": ("🌙", "Qualitat del son (durada)"),
    "stress": ("😌", "Nivell d'estrès"),
    "exercise": ("🚴", "Activitat física"),
    "temp_max": ("🌡️", "Temperatura màxima"),
    "temp_jump": ("📈", "Canvi de temperatura"),
    "humidity": ("💧", "Humitat"),
    "pressure": ("🧭", "Pressió atmosfèrica"),
}


def _render_factor_belt(contributions: list[dict]) -> None:
    """Renderitza barres divergents des del 0 (verd a la dreta, vermell a l'esquerra)."""
    sorted_items = sorted(
        contributions,
        key=lambda f: abs(float(f["contribution"])),
        reverse=True,
    )
    max_abs = max((abs(float(f["contribution"])) for f in sorted_items), default=1.0)
    max_abs = max(max_abs, 0.25)

    rows_html = []
    for item in sorted_items:
        feat = item["feature"]
        emoji, label = FEATURE_META_CA.get(feat, ("•", feat))
        val = float(item["contribution"])
        pct = min(abs(val) / max_abs * 48.0, 48.0)

        if val >= 0:
            val_color = "#10b981"
            bar_style = (
                f"left: 50%; width: {pct:.1f}%; background: #0d9488; "
                "border-radius: 0 6px 6px 0;"
            )
            direction = "Puja el benestar"
        else:
            val_color = "#e06c75"
            bar_style = (
                f"right: 50%; width: {pct:.1f}%; background: #de6b6b; "
                "border-radius: 6px 0 0 6px;"
            )
            direction = "Baixa el benestar"

        tooltip = html.escape(f"{label}: {val:+.2f} punts ({direction})")
        rows_html.append(
            f"""
            <div title="{tooltip}" style="margin-bottom: 14px; cursor: default;">
              <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; font-size: 0.95rem;">
                <span>{emoji} {html.escape(label)}</span>
                <span style="color: {val_color}; font-weight: 600; font-variant-numeric: tabular-nums;">{val:+.2f}</span>
              </div>
              <div style="position: relative; height: 24px; background: rgba(128, 128, 128, 0.16); border-radius: 8px; overflow: hidden;">
                <div style="position: absolute; top: 0; bottom: 0; {bar_style} transition: width 0.25s ease;"></div>
                <div style="position: absolute; left: 50%; top: 0; bottom: 0; width: 2px; background: rgba(180, 180, 180, 0.65); transform: translateX(-50%);"></div>
              </div>
            </div>
            """
        )

    st.html(
        f"""
        <div style="padding: 4px 0 8px 0;">
          {''.join(rows_html)}
        </div>
        """
    )


def get_weather_alerts(weather: dict) -> list[tuple[str, str]]:
    """Genera avisos meteorològics rellevants per a símptomes d'EM."""
    alerts: list[tuple[str, str]] = []
    temp_max = float(weather["temp_max"])
    temp_jump = float(weather["temp_jump"])
    humidity = float(weather["humidity"])
    pressure = float(weather["pressure"])

    if temp_max >= 28.0:
        alerts.append((
            "warning",
            f"🌡️ **Avís de calor per a demà ({temp_max:.1f} °C):** "
            "La calor elevada pot accentuar la fatiga (fenomen d'Uhthoff). "
            "Hidrata't bé i evita les hores centrals del dia.",
        ))
    elif temp_max >= 25.0:
        alerts.append((
            "info",
            f"☀️ **Temperatura càlida demà ({temp_max:.1f} °C):** "
            "Mantén una bona hidratació i busca espais frescos si notes fatiga.",
        ))

    if temp_jump >= 4.0:
        alerts.append((
            "warning",
            f"📈 **Pujada brusca de temperatura ({temp_jump:+.1f} °C vs. avui):** "
            "Els canvis tèrmics sobtats poden reduir el benestar demà.",
        ))
    elif temp_jump <= -4.0:
        alerts.append((
            "info",
            f"📉 **Baixada brusca de temperatura ({temp_jump:+.1f} °C vs. avui):** "
            "Abriga't bé per evitar rigidesa muscular.",
        ))

    if humidity >= 80.0:
        alerts.append((
            "info",
            f"💧 **Humitat elevada ({humidity:.0f}%):** "
            "Pot augmentar la sensació de xafogor o cansament.",
        ))

    if pressure <= 1005.0:
        alerts.append((
            "info",
            f"🧭 **Pressió atmosfèrica baixa ({pressure:.0f} hPa):** "
            "Algunes persones noten més molèsties quan baixa la pressió.",
        ))

    return alerts


def _render_weather_alerts(tomorrow, db_path: Path | str) -> None:
    weather = get_weather_for(tomorrow, db_path)
    if weather is None:
        return

    alerts = get_weather_alerts(weather)
    if alerts:
        for level, msg in alerts:
            if level == "warning":
                st.warning(msg)
            else:
                st.info(msg)
    else:
        st.caption(
            f"🌤️ Previsió de demà: {weather['temp_max']:.1f} °C "
            f"({weather['temp_jump']:+.1f} °C vs. avui) · "
            f"{weather['humidity']:.0f}% humitat · "
            f"{weather['pressure']:.0f} hPa — sense avisos meteorològics."
        )


def _load_mu(db_path: Path | str) -> list[float]:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT mean_json FROM model_state WHERE id = 1").fetchone()
    if row is None:
        return PRIOR_MEANS.tolist()
    return [float(v) for v in json.loads(row["mean_json"])]


def _render_actionable_tip(db_path: Path | str, current_score: float) -> None:
    """Mostra un consell accionable adaptat al registre d'avui i als pesos apresos."""
    mu = _load_mu(db_path)
    idx = {name: i for i, name in enumerate(FEATURE_NAMES)}
    stds = {name: float(FEATURE_STDS[i - 1]) for i, name in enumerate(FEATURE_NAMES) if i > 0}
    today_log = get_daily_log(db_path, today_local())

    sleep_today = float(today_log["sleep_hours"]) if today_log else 7.0
    stress_today = float(today_log["stress"]) if today_log else 5.0
    exercise_today = float(today_log["exercise"]) if today_log else 15.0

    candidates: list[tuple[str, float]] = []
    if sleep_today < 8.0:
        candidates.append((
            "dorms **1 hora més** aquesta nit",
            mu[idx["sleep_hours"]] * (1.0 / stds["sleep_hours"]),
        ))
    if stress_today > 3.0:
        candidates.append((
            "redueixes l'**estrès** amb una pausa o respiració",
            mu[idx["stress"]] * (-1.5 / stds["stress"]),
        ))
    if exercise_today < 45.0:
        candidates.append((
            "fas **20 minuts d'exercici** suau",
            mu[idx["exercise"]] * (20.0 / stds["exercise"]),
        ))

    if not candidates:
        st.success(
            "✨ **Bona feina avui:** Ja has cuidat el son, l'estrès i l'activitat física—"
            "mantén aquesta rutina aquesta nit."
        )
        return

    headroom = max(0.0, 9.5 - current_score)
    best_action, raw_delta = max(candidates, key=lambda item: item[1])
    best_delta = min(raw_delta, headroom)
    if best_delta > 0.05:
        st.success(
            f"💡 **Consell per a aquesta nit:** Si {best_action}, "
            f"la predicció per a demà puja **+{best_delta:.2f} punts**."
        )


def render_prediction_tab(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Mostra la predicció per a demà, el cinturó de factors i l'històric."""
    tomorrow = today_local() + timedelta(days=1)
    pred = get_prediction(tomorrow, db_path)

    st.subheader("Predicció per a demà")

    if pred is None:
        st.info(
            "Encara no hi ha predicció per a demà. "
            "Desa el registre diari d'avui per generar-la."
        )
        return

    score = float(pred["predicted_score"])
    label = _closest_label(WELLBEING_OPTIONS, score, "😐 Normal")
    st.metric("Benestar esperat per a demà", label)
    st.caption(f"Categoria basada en una escala numèrica interna de 0 a 10 (índex: {score:.1f}/10).")
    _render_weather_alerts(tomorrow, db_path)

    contributions = json.loads(pred["contributions_json"])
    if contributions:
        st.markdown("**Factors que contribueixen a la predicció**")
        _render_factor_belt(contributions)

    _render_actionable_tip(db_path, score)

    history = get_prediction_history(db_path)
    if not history.empty:
        hist_long = history.melt(
            id_vars=["date"],
            value_vars=["actual", "prediction"],
            var_name="Sèrie",
            value_name="Benestar",
        ).dropna()
        if not hist_long.empty:
            hist_long["Sèrie"] = hist_long["Sèrie"].map(
                {"actual": "Real", "prediction": "Predicció"}
            )
            hist_chart = (
                alt.Chart(hist_long)
                .mark_line(point=True)
                .encode(
                    x=alt.X("date:T", title="Data"),
                    y=alt.Y(
                        "Benestar:Q",
                        title="Benestar",
                        scale=alt.Scale(domain=[0.5, 10]),
                    ),
                    color=alt.Color(
                        "Sèrie:N",
                        scale=alt.Scale(
                            domain=["Real", "Predicció"],
                            range=["#0f172a", "#0d9488"],
                        ),
                    ),
                    tooltip=[
                        alt.Tooltip("date:T", title="Data"),
                        alt.Tooltip("Sèrie:N", title="Sèrie"),
                        alt.Tooltip("Benestar:Q", title="Benestar", format=".1f"),
                    ],
                )
                .properties(height=240)
                .interactive()
            )
            st.altair_chart(hist_chart, width="stretch")
