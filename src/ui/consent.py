from __future__ import annotations

from pathlib import Path

from src.db import DEFAULT_DB_PATH, get_connection, reset_db
from src.weather import geocode_city, get_location, refresh_weather, save_location

import streamlit as st

def get_consent(db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, bool]:
    """
    Llegeix els interruptors de consentiment des de SQLite com a booleans de Python
    """
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT log_symptoms, auto_weather, research_sharing
            FROM consent
            WHERE id = 1
            """
        ).fetchone()

    if row is None:
        return {
            "log_symptoms": False,
            "auto_weather": False,
            "research_sharing": False,
        }

    return { 
        "log_symptoms": bool(row["log_symptoms"]),
        "auto_weather": bool(row["auto_weather"]),
        "research_sharing": bool(row["research_sharing"]),
    }

def save_consent(
    db_path: Path | str,
    log_symptoms: bool,
    auto_weather: bool,
    research_sharing: bool,
) -> None:
    """Desa els interruptors de consentiment a SQLite."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE consent
            SET log_symptoms = ?,
                auto_weather = ?,
                research_sharing = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
            """,
            (
                int(log_symptoms),
                int(auto_weather),
                int(research_sharing),
            ),
        )
        conn.commit()


def render_consent_tab(db_path: Path | str = DEFAULT_DB_PATH)->None:
    """
    Mostra els interruptors de consentiment granular, l'avís clínic i el restabliment de dades
    """
    st.subheader("Privacitat i consentiment")
    st.warning("Eina únicament informativa: Demà, millor no diagnostica ni substitueix "
               "decisions clíniques. Totes les dades romanen locals en aquest dispositiu llevat que ho acceptis.")

    current = get_consent(db_path)
    with st.form("consent_form"):
        log_symptoms = st.toggle(
            "Registre diari de símptomes i fatiga",
            value=current["log_symptoms"],
            help="Necessari per registrar el teu benestar diari i actualitzar el teu model personal",
        )
        auto_weather = st.toggle(
            "Consulta automàtica de la meteorologia local (Open-Meteo)",
            value=current["auto_weather"],
            help="Obté la temperatura, la humitat i la pressió de la teva ciutat.",
        )
        research_sharing = st.toggle(
            "Comparteix patrons anonimitzats per a la recerca en esclerosi múltiple",
            value=current["research_sharing"],
            help="Només amb acceptació explícita; mai no es recullen noms ni identificadors.",
        )

        saved = st.form_submit_button("Desa les preferències de consentiment", type="primary")

    if saved:
        save_consent(
            db_path=db_path,
            log_symptoms=log_symptoms,
            auto_weather=auto_weather,
            research_sharing=research_sharing,
        )
        st.success("Preferències de consentiment desades.")
        st.rerun()

    st.divider()
    st.subheader("📍 Ubicació meteorològica")
    loc = get_location(db_path)
    st.caption(f"Ubicació actual: **{loc['city']}** ({loc['lat']:.2f}, {loc['lon']:.2f})")
    with st.form("location_form"):
        city_query = st.text_input("Ciutat", value=loc["city"])
        loc_saved = st.form_submit_button("Actualitza ubicació")
    if loc_saved:
        resolved = geocode_city(city_query)
        if resolved is None:
            st.error("No s'ha trobat aquesta ciutat. Prova-ho amb un altre nom.")
        else:
            name, lat, lon = resolved
            save_location(name, lat, lon, db_path)
            try:
                refresh_weather(db_path, lat=lat, lon=lon)
            except Exception:
                pass
            st.success(f"Ubicació actualitzada a **{name}**.")
            st.rerun()

    st.divider()
    st.subheader("Zona de perill")

    if st.button("Suprimeix totes les meves dades locals", type="secondary"):
        reset_db(db_path)
        st.success("S'han suprimit tots els registres locals, la memòria cau meteorològica, l'estat del model i les despeses.")
        st.rerun()