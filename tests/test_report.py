from datetime import date, timedelta
from pathlib import Path

from src.db import init_db
from src.report import build_report_pdf, low_streak, report_days, summary
from src.ui.daily_log import save_daily_log

TODAY = date(2026, 12, 12)


def log(db_path: Path, day: date, wellbeing: float, sleep: float = 7.0) -> None:
    save_daily_log(db_path, day, wellbeing=wellbeing, fatigue=10 - wellbeing,
                   sleep_hours=sleep, stress=5.0, exercise=20.0)


def test_one_entry_per_day_with_gaps(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    log(db_path, TODAY, 1.0)
    days = report_days(db_path, 30, TODAY)
    assert len(days) == 30
    assert days[0]["date"] == TODAY - timedelta(days=29)
    assert days[-1]["wellbeing"] == 1.0
    assert days[-2]["wellbeing"] is None  # not logged: stays empty


def test_summary_compares_before_and_the_low_days(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    for back in range(3, 10):  # a normal week...
        log(db_path, TODAY - timedelta(days=back), 7.0, sleep=8.0)
    for back in range(3):  # ...then 3 bad days
        log(db_path, TODAY - timedelta(days=back), 2.0, sleep=5.0)

    info = summary(report_days(db_path, 30, TODAY))
    assert info["streak"] == 3
    assert info["streak_start"] == TODAY - timedelta(days=2)
    assert info["logged"] == 10
    assert info["before"]["wellbeing"] == 7.0
    assert info["recent"]["wellbeing"] == 2.0
    assert info["recent"]["sleep_hours"] == 5.0


def test_low_streak_needs_days_in_a_row_up_to_now() -> None:
    def day(back: int, wellbeing: float | None) -> dict:
        return {"date": TODAY - timedelta(days=back), "wellbeing": wellbeing}

    assert low_streak([day(2, 2.0), day(1, 2.0), day(0, 2.0)]) == 3
    assert low_streak([day(2, 2.0), day(1, 7.0), day(0, 2.0)]) == 1
    assert low_streak([day(2, 2.0), day(1, None), day(0, 2.0)]) == 1  # gap breaks it
    assert low_streak([day(3, 2.0), day(2, 2.0), day(1, None), day(0, None)]) == 0  # old


def test_pdf_is_made_even_without_data(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    assert build_report_pdf(today=TODAY, db_path=db_path).startswith(b"%PDF")
    log(db_path, TODAY, 1.0)
    assert build_report_pdf(today=TODAY, db_path=db_path).startswith(b"%PDF")
