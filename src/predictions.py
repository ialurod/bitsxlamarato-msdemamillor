import json

from datetime import timedelta

import numpy as np
import pandas as pd

from src.db import DEFAULT_DB_PATH, get_connection
from src.features import FEATURE_NAMES, build_features

from src.model import (
    initialize_model,
    update_model,
    prediction_interval,
)

from src.weather import get_weather_for, today_local

def rebuild_model(conn, as_of):
    mu, cov = initialize_model()
    rows = conn.execute(
        """
        SELECT
            p.features_json,
            d.wellbeing

        FROM predictions AS p
        JOIN daily_logs AS d
            ON p.target_date = d.date
        WHERE p.target_date <= ?
        ORDER BY p.target_date ASC
        """,
        (as_of.isoformat(),)

    ).fetchall()

    n_updates = 0

    for row in rows:
        x = np.array(
            json.loads(row["features_json"]),
            dtype=float
        )

        y = float(row["wellbeing"])

        new_mu, new_cov = update_model(
            x, y, mu, cov
        )

        if not (
            np.array_equal(new_mu, mu)
            and np.array_equal(new_cov, cov)
        ):
            n_updates += 1

        mu, cov = new_mu, new_cov

    return mu, cov, n_updates

def persist_model(conn, mu, cov, n_updates):

    conn.execute(
        """
        INSERT INTO model_state (
            id,
            feature_names_json,
            mean_json,
            cov_json,
            n_updates
        )
        VALUES (1, ?, ?, ?, ?)

        ON CONFLICT(id) DO UPDATE SET
            feature_names_json = excluded.feature_names_json,
            mean_json = excluded.mean_json,
            cov_json = excluded.cov_json,
            n_updates = excluded.n_updates,
            updated_at = CURRENT_TIMESTAMP
        """,
        (
            json.dumps(list(FEATURE_NAMES)),
            json.dumps(mu.tolist()),
            json.dumps(cov.tolist()),
            int(n_updates),
        )
    )


def calculate_contributions(x, mu, cov):

    contributions = x * mu

    coefficient_stds = np.sqrt(
        np.maximum(np.diag(cov), 0)
    )

    factors = []

    for i in range(1, len(FEATURE_NAMES)):

        contribution = float(contributions[i])

        contribution_std = float(
            abs(x[i]) * coefficient_stds[i]
        )

        lower = contribution - 1.96 * contribution_std
        upper = contribution + 1.96 * contribution_std

        factors.append({
            "feature": FEATURE_NAMES[i],
            "coefficient": float(mu[i]),
            "standardized_value": float(x[i]),
            "contribution": contribution,
            "lower": lower,
            "upper": upper,
            "reliable": bool(lower > 0 or upper < 0),
        })

    return sorted(
        factors,
        key=lambda factor: abs(factor["contribution"]),
        reverse=True,
    )

def update_and_predict(db_path=DEFAULT_DB_PATH):

    today = today_local()
    tomorrow = today + timedelta(days=1)

    weather = get_weather_for(tomorrow, db_path)

    with get_connection(db_path) as conn:

        conn.execute("BEGIN IMMEDIATE")

        mu, cov, n_updates = rebuild_model(
            conn, today
        )

        persist_model(
            conn, mu, cov, n_updates
        )

        daily_log = conn.execute(
            """
            SELECT *
            FROM daily_logs
            WHERE date = ?
            """,
            (today.isoformat(),)
        ).fetchone()

        if daily_log is None or weather is None:
            return None

        x = build_features(
            dict(daily_log),
            weather
        )

        prediction, lower, upper = prediction_interval(
            x, mu, cov
        )

        contributions = calculate_contributions(
            x, mu, cov
        )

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

            ON CONFLICT(target_date) DO UPDATE SET
                source_date = excluded.source_date,
                features_json = excluded.features_json,
                predicted_score = excluded.predicted_score,
                lower_bound = excluded.lower_bound,
                upper_bound = excluded.upper_bound,
                contributions_json = excluded.contributions_json,
                created_at = CURRENT_TIMESTAMP
            """,
            (
                tomorrow.isoformat(),
                today.isoformat(),
                json.dumps(x.tolist()),
                float(prediction),
                float(lower),
                float(upper),
                json.dumps(contributions),
            )
        )
        conn.commit()

    return prediction

def get_prediction(day, db_path=DEFAULT_DB_PATH):

    day = (
        day.isoformat()
        if hasattr(day, "isoformat")
        else str(day)
    )

    with get_connection(db_path) as conn:

        row = conn.execute(
            """
            SELECT *
            FROM predictions
            WHERE target_date = ?
            """,
            (day,)
        ).fetchone()

    return dict(row) if row is not None else None

def get_prediction_history(db_path=DEFAULT_DB_PATH):

    with get_connection(db_path) as conn:

        history = pd.read_sql_query(
            """
            WITH dates AS (
                SELECT date FROM daily_logs

                UNION

                SELECT target_date AS date
                FROM predictions
            )

            SELECT
                dates.date,
                d.wellbeing AS actual,
                p.predicted_score AS prediction,
                p.lower_bound AS lower,
                p.upper_bound AS upper

            FROM dates

            LEFT JOIN daily_logs AS d
                ON dates.date = d.date

            LEFT JOIN predictions AS p
                ON dates.date = p.target_date

            ORDER BY dates.date ASC
            """,
            conn
        )

    history["date"] = pd.to_datetime(history["date"])

    return history