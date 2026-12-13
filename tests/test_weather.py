"""Proves per al client d'Open-Meteo. No criden mai l'API real."""

from datetime import date

import pytest
import requests

from src import weather
from src.db import init_db

TODAY = date(2026, 12, 11)

FAKE_DAILY = {
    "time": ["2026-12-09", "2026-12-10", "2026-12-11", "2026-12-12"],
    "temperature_2m_max": [13.8, 14.6, 16.1, 15.0],
    "relative_humidity_2m_mean": [71, 65, 70, 76],
    "surface_pressure_mean": [1023.9, 1019.3, 1014.2, 1018.2],
}


class FakeResponse:
    """Substitueix requests.Response: només els dos mètodes que usa weather.py."""

    def __init__(self, daily):
        self._daily = daily

    def raise_for_status(self):
        pass

    def json(self):
        return {"daily": self._daily}


@pytest.fixture
def db_path(tmp_path):
    """Una base de dades nova i buida per a cada prova."""
    path = tmp_path / "test.db"
    init_db(path)
    return path


@pytest.fixture
def online(monkeypatch):
    """Xarxa simulada que sempre respon FAKE_DAILY, i 'avui' congelat a TODAY."""
    monkeypatch.setattr(weather, "today_local", lambda: TODAY)
    monkeypatch.setattr(
        weather.requests, "get", lambda *args, **kwargs: FakeResponse(FAKE_DAILY)
    )


def go_offline(monkeypatch):
    """Fa que cada crida de xarxa falli, com si no hi hagués Wi-Fi."""

    def no_network(*args, **kwargs):
        raise requests.ConnectionError("sense xarxa")

    monkeypatch.setattr(weather.requests, "get", no_network)


def test_parse_daily_makes_one_row_per_day():
    rows = weather.parse_daily(FAKE_DAILY, TODAY)
    assert [r["date"] for r in rows] == FAKE_DAILY["time"]
    assert rows[1]["temp_max"] == 14.6
    assert rows[1]["humidity"] == 65
    assert rows[1]["pressure"] == 1019.3


def test_temp_jump_is_change_from_previous_day():
    rows = weather.parse_daily(FAKE_DAILY, TODAY)
    assert rows[0]["temp_jump"] == 0.0
    assert rows[1]["temp_jump"] == pytest.approx(0.8)
    assert rows[3]["temp_jump"] == pytest.approx(-1.1)

    rows = weather.parse_daily(FAKE_DAILY, TODAY, prev_temp_max=12.0)
    assert rows[0]["temp_jump"] == pytest.approx(1.8)


def test_today_and_future_are_marked_as_forecast():
    rows = weather.parse_daily(FAKE_DAILY, TODAY)
    assert [r["is_forecast"] for r in rows] == [0, 0, 1, 1]


def test_days_with_missing_values_are_skipped():
    daily = {key: list(values) for key, values in FAKE_DAILY.items()}
    daily["surface_pressure_mean"][2] = None
    rows = weather.parse_daily(daily, TODAY)
    assert [r["date"] for r in rows] == ["2026-12-09", "2026-12-10", "2026-12-12"]


def test_get_weather_for_downloads_and_caches(db_path, online):
    result = weather.get_weather_for("2026-12-12", db_path)
    assert result["temp_max"] == 15.0
    assert weather.get_cached("2026-12-10", db_path) is not None


def test_downloads_at_most_once_per_day(db_path, online, monkeypatch):
    calls = []

    def counting_get(*args, **kwargs):
        calls.append(1)
        return FakeResponse(FAKE_DAILY)

    monkeypatch.setattr(weather.requests, "get", counting_get)

    weather.get_weather_for("2026-12-11", db_path)
    weather.get_weather_for("2026-12-12", db_path)
    weather.refresh_if_needed(db_path)

    assert len(calls) == 1


def test_forecast_is_replaced_by_real_value(db_path, online, monkeypatch):
    weather.get_weather_for("2026-12-12", db_path)

    real = {key: list(values) for key, values in FAKE_DAILY.items()}
    real["temperature_2m_max"][3] = 17.0
    monkeypatch.setattr(weather, "today_local", lambda: date(2026, 12, 13))
    monkeypatch.setattr(
        weather.requests, "get", lambda *args, **kwargs: FakeResponse(real)
    )

    result = weather.get_weather_for("2026-12-12", db_path)
    assert result["temp_max"] == 17.0
    assert result["is_forecast"] == 0


def test_offline_returns_cached_value(db_path, online, monkeypatch):
    weather.get_weather_for("2026-12-12", db_path)
    go_offline(monkeypatch)
    assert weather.get_weather_for("2026-12-12", db_path)["temp_max"] == 15.0


def test_offline_with_empty_cache_returns_none(db_path, monkeypatch):
    go_offline(monkeypatch)
    assert weather.get_weather_for("2026-12-12", db_path) is None
