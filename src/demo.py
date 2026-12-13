"""Generador de pacient de demostració de 30 dies per a Mode jurat / demo."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import numpy as np

from src.db import DEFAULT_DB_PATH, get_connection, init_db
from src.features import build_features
from src.model import initialize_model, prediction_interval, update_model
from src.predictions import calculate_contributions, persist_model, update_and_predict
from src.synthetic import simulate_patient
from src.weather import fetch_daily, parse_daily, save_rows, today_local


def _build_demo_weather(n_days: int, seed: int) -> list[dict]:
    """Obté meteorologia real recent (o sintètica si no hi ha connexió) per a n_days + 1 dies."""
    today = today_local()
    start_day = today - timedelta(days=n_days - 1)
    needed_dates = [(start_day + timedelta(days=i)).isoformat() for i in range(n_days + 1)]

    try:
        daily = fetch_daily(past_days=max(n_days, 30), forecast_days=2)
        parsed = parse_daily(daily, today)
        by_date = {row["date"]: row for row in parsed}
        if all(d in by_date for d in needed_dates):
            return [by_date[d] for d in needed_dates]
    except Exception:
        pass

    rng = np.random.default_rng(seed)
    rows: list[dict] = []
    prev_temp = 19.0
    for i, day_str in enumerate(needed_dates):
        temp = float(np.clip(prev_temp + rng.normal(0.0, 2.2), 10.0, 32.0))
        rows.append(
            {
                "date": day_str,
                "temp_max": round(temp, 1),
                "temp_jump": 0.0 if i == 0 else round(temp - prev_temp, 1),
                "humidity": round(float(np.clip(rng.normal(65.0, 10.0), 35.0, 92.0)), 1),
                "pressure": round(float(np.clip(rng.normal(1013.0, 6.0), 995.0, 1030.0)), 1),
                "is_forecast": int(i == n_days),
            }
        )
        prev_temp = temp
    return rows


# The last days of the "low wellbeing" demo: getting worse, all <= 3.5,
# so the clinician alert (3 calendar days in a row) is triggered.
BAD_DAYS = (
    {"wellbeing": 2.5, "fatigue": 8.0, "sleep_hours": 5.0, "stress": 8.0, "exercise": 0.0},
    {"wellbeing": 2.5, "fatigue": 8.0, "sleep_hours": 4.5, "stress": 8.0, "exercise": 0.0},
    {"wellbeing": 1.0, "fatigue": 9.5, "sleep_hours": 4.5, "stress": 9.5, "exercise": 0.0},
)


def make_last_days_bad(records: list[dict], bad_days: tuple[dict, ...] = BAD_DAYS) -> list[dict]:
    """Copy of `records` with the last len(bad_days) days replaced by bad days.
    Only the answers change; the dates stay the same."""
    changed = [dict(record) for record in records]
    for record, bad in zip(changed[-len(bad_days):], bad_days):
        record.update(bad)
    return changed


def load_demo_patient(
    db_path: Path | str = DEFAULT_DB_PATH,
    n_days: int = 30,
    seed: int = 42,
    end_badly: bool = False,
) -> None:
    """Carrega un pacient sintètic de 30 dies amb historial de prediccions i model entrenat.

    With end_badly=True the last 3 days (ending today) have low wellbeing,
    to show the clinician alert in the demo.
    """
    init_db(db_path)
    weather = _build_demo_weather(n_days=n_days, seed=seed)
    save_rows(weather, db_path)

    records, _ = simulate_patient(weather[:-1], seed=seed)
    if end_badly:
        # Before training, so the model also learns from these bad days.
        records = make_last_days_bad(records)

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM daily_logs")
        conn.execute("DELETE FROM predictions")
        conn.execute("DELETE FROM model_state")

        mu, cov = initialize_model()
        n_updates = 0

        for i, rec in enumerate(records):
            conn.execute(
                """
                INSERT INTO daily_logs (
                    date, wellbeing, fatigue, sleep_hours, stress, exercise
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    rec["date"],
                    float(rec["wellbeing"]),
                    float(rec["fatigue"]),
                    float(rec["sleep_hours"]),
                    float(rec["stress"]),
                    float(rec["exercise"]),
                ),
            )

            if i < len(records) - 1:
                next_rec = records[i + 1]
                x = build_features(rec, weather[i + 1])
                pred, lower, upper = prediction_interval(x, mu, cov)
                contribs = calculate_contributions(x, mu, cov)
                conn.execute(
                    """
                    INSERT INTO predictions (
                        target_date,
                        source_date,
                        features_json,
                        predicted_score,
                        lower_bound,
                        upper_bound,
                        contributions_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        next_rec["date"],
                        rec["date"],
                        json.dumps(x.tolist()),
                        float(pred),
                        float(lower),
                        float(upper),
                        json.dumps(contribs),
                    ),
                )
                new_mu, new_cov = update_model(x, float(next_rec["wellbeing"]), mu, cov)
                if not (np.array_equal(new_mu, mu) and np.array_equal(new_cov, cov)):
                    n_updates += 1
                mu, cov = new_mu, new_cov

        persist_model(conn, mu, cov, n_updates)
        conn.commit()

    update_and_predict(db_path)
