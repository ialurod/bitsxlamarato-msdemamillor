"""Proves per a la persistència del registre diari i el càlcul de la ratxa."""

from datetime import date
from pathlib import Path

from src.db import init_db
from src.ui.daily_log import (
    compute_streak,
    get_daily_log,
    get_recent_logs,
    has_sustained_low_wellbeing,
    save_daily_log,
)


def test_save_and_update_daily_log(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    today = date(2026, 12, 11)

    save_daily_log(
        db_path, today, wellbeing=7.0, fatigue=3.5, sleep_hours=8.0, stress=2.0, exercise=30.0
    )
    saved = get_daily_log(db_path, today)
    assert saved is not None
    assert saved["wellbeing"] == 7.0
    assert saved["sleep_hours"] == 8.0

    save_daily_log(
        db_path, today, wellbeing=8.5, fatigue=2.0, sleep_hours=8.5, stress=1.5, exercise=20.0
    )
    updated = get_daily_log(db_path, today)
    assert updated is not None
    assert updated["wellbeing"] == 8.5
    assert len(get_recent_logs(db_path, limit=10)) == 1


def test_compute_streak_with_gap(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)

    for d in (date(2026, 12, 8), date(2026, 12, 10), date(2026, 12, 11)):
        save_daily_log(
            db_path, d, wellbeing=6.0, fatigue=4.0, sleep_hours=7.0, stress=3.0, exercise=15.0
        )

    assert compute_streak(db_path, reference_date=date(2026, 12, 11)) == 2
    assert compute_streak(db_path, reference_date=date(2026, 12, 12)) == 2
    assert compute_streak(db_path, reference_date=date(2026, 12, 13)) == 0


def test_has_sustained_low_wellbeing(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)

    today = date(2026, 12, 12)
    for d in (date(2026, 12, 10), date(2026, 12, 11)):
        save_daily_log(db_path, d, wellbeing=3.0, fatigue=8.0, sleep_hours=5.5, stress=8.0, exercise=0.0)
    assert has_sustained_low_wellbeing(db_path, reference_date=today) is False

    save_daily_log(
        db_path, today, wellbeing=1.0, fatigue=9.5, sleep_hours=4.5, stress=8.0, exercise=0.0
    )
    assert has_sustained_low_wellbeing(db_path, reference_date=today) is True
    # Tomorrow, before logging, the run (10-12) still counts: it ended yesterday.
    assert has_sustained_low_wellbeing(db_path, reference_date=date(2026, 12, 13)) is True
    # Two days later with no new log, the alert is off.
    assert has_sustained_low_wellbeing(db_path, reference_date=date(2026, 12, 14)) is False


def test_low_wellbeing_needs_calendar_days_in_a_row(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    # Three bad entries, but with gaps (Monday, Thursday, Saturday): not "3 days in a row".
    for d in (date(2026, 12, 7), date(2026, 12, 10), date(2026, 12, 12)):
        save_daily_log(db_path, d, wellbeing=1.0, fatigue=9.0, sleep_hours=5.0, stress=8.0, exercise=0.0)
    assert has_sustained_low_wellbeing(db_path, reference_date=date(2026, 12, 12)) is False

    # One good day in the middle also breaks the run.
    save_daily_log(db_path, date(2026, 12, 11), wellbeing=7.5, fatigue=3.0, sleep_hours=8.0, stress=3.0, exercise=30.0)
    assert has_sustained_low_wellbeing(db_path, reference_date=date(2026, 12, 12)) is False

