"""Punt d'entrada de Streamlit per a Demà, millor."""

import streamlit as st

from src.db import DEFAULT_DB_PATH, init_db

from src.ui.consent import render_consent_tab, get_consent
from src.ui.daily_log import (
    clinician_alert_dialog,
    get_daily_log,
    recent_logs_dialog,
    render_daily_log_tab,
)
from src.costs import init_costs_db
from src.contacts import add_demo_clinical_team, init_contacts_db
from src.costs_demo import load_demo_data
from src.demo import load_demo_patient
from src.ui.contacts import render_contacts_tab
from src.ui.costs import render_aid_header, render_aids_tab, render_costs_tab

from src.weather import refresh_if_needed, today_local

from src.ui.simulation import render_simulation_tab

from src.ui.prediction import render_prediction_tab

@st.dialog("🔮 Predicció de demà")
def prediction_dialog() -> None:
    if get_daily_log(DEFAULT_DB_PATH, today_local()) is None:
        st.warning(
            "Encara no has respost el registre d'avui. "
            "Si el respons primer, la predicció serà més ajustada."
        )
        col_answer, col_anyway = st.columns(2)
        if col_answer.button("📝 Respon el d'avui", type="primary", width="stretch"):
            st.rerun()
        if not col_anyway.button("Mostra-la igualment", width="stretch"):
            return
        st.caption("Feta només amb les dades fins ahir.")
    show_prediction()


def show_prediction() -> None:
    render_prediction_tab()


def _clear_today_form_state() -> None:
    date_key = today_local().isoformat()
    for prefix in ("wellbeing", "fatigue", "sleep", "stress", "exercise", "custom_exercise"):
        st.session_state.pop(f"{prefix}_{date_key}", None)


def main() -> None:

    st.set_page_config(
        page_title="Horitzó",
        page_icon="assets/horitzo-icon.svg",
        layout="centered",
    )
    init_db()
    init_costs_db()
    init_contacts_db()

    st.html(
        "<style>[data-testid='stNumberInputStepDown'],"
        "[data-testid='stNumberInputStepUp'] {display: none;}</style>"
    )

    consent = get_consent()
    accepted = consent["log_symptoms"] and consent["auto_weather"]

    # Header: the app logo (with its name) and slogan on the left,
    # the hackathon logo and the privacy button on the right.
    col_title, col_event, col_settings = st.columns([5, 4, 1], vertical_alignment="center")
    with col_title:
        st.image("assets/horitzo-logo.svg", width="stretch")
        st.markdown("#### Més previsió, més autonomia.")
    with col_event:
        st.image("assets/bitsxlamarato_logo.svg", width="stretch")
    if accepted:
        with col_settings:
            with st.popover("⚙️", help="Privacitat i consentiment"):
                render_consent_tab()
    st.caption(
        "Eina informativa d'evolució de símptomes i costos ocults per a l'esclerosi múltiple. "
        "No diagnostica ni substitueix decisions clíniques."
    )

    if not accepted:
        st.info(
            "Si us plau, accepta els dos consentiments obligatoris a continuació (registre de símptomes i "
            "meteorologia automàtica) per desbloquejar l'aplicació."
        )
        render_consent_tab()
        return

    if "weather_checked" not in st.session_state:
        with st.spinner("Actualitzant la meteorologia…"):
            refresh_if_needed()
        st.session_state["weather_checked"] = True

    render_aid_header()

    demo_mode = st.sidebar.toggle(
        "Mode jurat / demo",
        value=False,
        key="jury_demo_mode",
        help="Mostra la pestanya de simulació per a demostracions i avaluació del model.",
    )
    if demo_mode and st.sidebar.button(
        "📊 Carrega pacient de demo (30 dies)",
        use_container_width=True,
    ):
        load_demo_patient()
        load_demo_data(today_local())
        _clear_today_form_state()
        st.rerun()
    if demo_mode and st.sidebar.button(
        "🚨 Pacient amb 3 dies dolents (avís clínic)",
        use_container_width=True,
    ):
        load_demo_patient(end_badly=True)
        load_demo_data(today_local())
        add_demo_clinical_team()
        _clear_today_form_state()
        st.session_state["show_clinician_alert"] = True
        st.rerun()

    tab_labels = ["📝 Registre diari", "💶 Costos", "📄 Ajuts econòmics", "🩺 Professionals"]
    if demo_mode:
        tab_labels.append("🔬 Simulació")
    tabs = st.tabs(tab_labels)

    with tabs[0]:
        col_prediction, col_recent = st.columns(2)
        with col_prediction:
            if st.button("🔮 Predicció de demà", type="primary", width="stretch"):
                prediction_dialog()
        with col_recent:
            if st.button("📅 Últims registres", width="stretch"):
                recent_logs_dialog()
        if st.session_state.pop("show_clinician_alert", False):
            clinician_alert_dialog()
        elif st.session_state.pop("show_prediction_after_save", False):
            prediction_dialog()
        render_daily_log_tab()
        render_prediction_tab()
    with tabs[1]:
        render_costs_tab()
    with tabs[2]:
        render_aids_tab()
    with tabs[3]:
        render_contacts_tab()
    if demo_mode:
        with tabs[4]:
            render_simulation_tab()


if __name__ == "__main__":
    main()
