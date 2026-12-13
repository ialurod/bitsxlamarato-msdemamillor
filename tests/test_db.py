"""Proves per a la inicialització de l'esquema SQLite i les funcions de restabliment."""

from pathlib import Path

from src.db import get_connection, init_db, reset_db

EXPECTED_TABLES = {
    "daily_logs",
    "weather_cache",
    "model_state",
    "consent",
    "expenses",
    "aid_applications",
}


def test_init_db_creates_tables_and_default_consent(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        table_names = {row["name"] for row in rows}
        assert EXPECTED_TABLES.issubset(table_names)

        consent = conn.execute("SELECT * FROM consent WHERE id = 1").fetchone()
        assert consent is not None
        assert consent["log_symptoms"] == 0
        assert consent["auto_weather"] == 0
        assert consent["research_sharing"] == 0


def test_init_db_is_idempotent_and_reset_clears_data(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    init_db(db_path)

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO daily_logs (date, wellbeing, fatigue, sleep_hours, stress, exercise)
            VALUES ('2026-12-11', 6.5, 4.0, 7.5, 3.0, 20.0)
            """
        )
        conn.commit()

    reset_db(db_path)

    with get_connection(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM daily_logs").fetchone()[0]
        assert count == 0
        consent = conn.execute("SELECT * FROM consent WHERE id = 1").fetchone()
        assert consent is not None


def test_a_session_that_only_reads_does_not_undo_another_session(tmp_path: Path) -> None:
    # Two people using the app at once (Streamlit Cloud): session A opens the
    # database, session B saves a day, then A finishes a read. A must not
    # write its old copy back over B's change.
    db_path = tmp_path / "test.db"
    init_db(db_path)
    session_a = get_connection(db_path)

    with get_connection(db_path) as session_b:
        session_b.execute(
            "INSERT INTO daily_logs (date, wellbeing, fatigue, sleep_hours, stress, exercise) "
            "VALUES ('2026-12-12', 5.0, 5.0, 7.0, 5.0, 0.0)"
        )
        session_b.commit()

    with session_a:
        session_a.execute("SELECT COUNT(*) FROM daily_logs").fetchone()

    with get_connection(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM daily_logs").fetchone()[0] == 1
