"""Client meteorològic d'Open-Meteo amb memòria cau SQLite perquè l'aplicació també funcioni fora de línia."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from src.db import DEFAULT_DB_PATH, get_connection

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

DEFAULT_LAT = 41.39
DEFAULT_LON = 2.17
TIMEZONE = "Europe/Madrid"

DAILY_VARIABLES = [
    "temperature_2m_max",
    "relative_humidity_2m_mean",
    "surface_pressure_mean",
]


def today_local() -> date:
    """Data d'avui a Barcelona (no UTC), perquè 'avui' canviï a la mitjanit local."""
    return datetime.now(ZoneInfo(TIMEZONE)).date()


def fetch_daily(
    lat: float = DEFAULT_LAT,
    lon: float = DEFAULT_LON,
    past_days: int = 30,
    forecast_days: int = 2,
) -> dict:
    """Descarrega la meteorologia diària (passat recent + previsió) i retorna el bloc 'daily'.

    Llança requests.RequestException si no hi ha xarxa o l'API falla.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": ",".join(DAILY_VARIABLES),
        "past_days": past_days,
        "forecast_days": forecast_days,
        "timezone": TIMEZONE,
    }
    response = requests.get(FORECAST_URL, params=params, timeout=5)
    response.raise_for_status()
    return response.json()["daily"]


def parse_daily(
    daily: dict, today: date, prev_temp_max: float | None = None
) -> list[dict]:
    """Converteix les llistes de columnes d'Open-Meteo en una fila per dia.

    prev_temp_max és la temperatura màxima del dia *anterior* al primer dia,
    si la coneixem (de la memòria cau), perquè el primer temp_jump també sigui correcte.
    """
    rows = []
    for i, day in enumerate(daily["time"]):
        temp_max = daily["temperature_2m_max"][i]
        humidity = daily["relative_humidity_2m_mean"][i]
        pressure = daily["surface_pressure_mean"][i]

        if temp_max is None or humidity is None or pressure is None:
            prev_temp_max = temp_max
            continue

        if prev_temp_max is None:
            temp_jump = 0.0
        else:
            temp_jump = round(temp_max - prev_temp_max, 1)

        rows.append(
            {
                "date": day,
                "temp_max": temp_max,
                "temp_jump": temp_jump,
                "humidity": humidity,
                "pressure": pressure,
                "is_forecast": int(date.fromisoformat(day) >= today),
            }
        )
        prev_temp_max = temp_max
    return rows


def save_rows(rows: list[dict], db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Insereix o sobreescriu files a weather_cache (una fila per data)."""
    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO weather_cache
                (date, temp_max, temp_jump, humidity, pressure, is_forecast)
            VALUES
                (:date, :temp_max, :temp_jump, :humidity, :pressure, :is_forecast)
            """,
            rows,
        )
        conn.commit()


def get_cached(day: str, db_path: Path | str = DEFAULT_DB_PATH) -> dict | None:
    """Llegeix un dia de la memòria cau, o None si no el tenim."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM weather_cache WHERE date = ?", (day,)
        ).fetchone()
    return dict(row) if row else None


def refresh_weather(
    db_path: Path | str = DEFAULT_DB_PATH,
    lat: float = DEFAULT_LAT,
    lon: float = DEFAULT_LON,
    past_days: int = 30,
    forecast_days: int = 2,
) -> int:
    """Descarrega, processa i desa. Retorna quants dies s'han desat."""
    daily = fetch_daily(lat, lon, past_days, forecast_days)

    first_day = date.fromisoformat(daily["time"][0])
    day_before = get_cached((first_day - timedelta(days=1)).isoformat(), db_path)
    prev_temp_max = day_before["temp_max"] if day_before else None

    rows = parse_daily(daily, today_local(), prev_temp_max)
    save_rows(rows, db_path)
    return len(rows)


def refresh_if_needed(db_path: Path | str = DEFAULT_DB_PATH) -> bool:
    """Descarrega com a màxim un cop al dia. Retorna True si s'han descarregat dades noves.

    Sabem que ja hem descarregat avui si la previsió de demà és a la memòria cau:
    una descàrrega feta ahir només arriba fins avui.
    """
    tomorrow = (today_local() + timedelta(days=1)).isoformat()
    if get_cached(tomorrow, db_path) is not None:
        return False

    try:
        refresh_weather(db_path)
    except requests.RequestException:
        return False
    return True


def get_weather_for(
    day: date | str, db_path: Path | str = DEFAULT_DB_PATH
) -> dict | None:
    """Meteorologia per a un dia, descarregant primer només si no ho hem fet avui.

    Retorna un diccionari amb date, temp_max, temp_jump, humidity, pressure i
    is_forecast, o None si no tenim dades (fora de línia i res a la memòria cau).
    """
    if isinstance(day, date):
        day = day.isoformat()
    refresh_if_needed(db_path)
    return get_cached(day, db_path)

import requests


def fetch_historical_weather(start_date, end_date):
    url = "https://archive-api.open-meteo.com/v1/archive"

    params = {
        "latitude": 41.39,
        "longitude": 2.17,
        "start_date": start_date,
        "end_date": end_date,
        "daily": (
            "temperature_2m_max,"
            "relative_humidity_2m_mean,"
            "surface_pressure_mean"
        ),
        "timezone": "Europe/Madrid",
    }

    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()

    return response.json()["daily"]