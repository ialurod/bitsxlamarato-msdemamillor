
import numpy as np
import pandas as pd

from src.model import (
    initialize_model,
    predict,
    prediction_interval,
    update_model,
)

from src.features import build_features


def evaluate_model(records, weather):

    mu, cov = initialize_model()

    static_mu = mu.copy()

    results = []

    mu_history = [mu.copy()]
    cov_history = [cov.copy()]

    for i in range(len(records) - 1):

        current_day = records[i]
        next_day = records[i + 1]

        x = build_features(current_day, weather[i + 1])

        y = next_day["wellbeing"]

        prediction, lower, upper = prediction_interval(
            x, mu, cov
        )

        prediction = float(np.clip(prediction, 1, 9.5))

        static_prediction = float(
            np.clip(predict(x, static_mu), 1, 9.5)
        )

        baseline = current_day["wellbeing"]

        results.append({
            "date": next_day["date"],
            "actual": y,
            "prediction": prediction,
            "static_prediction": static_prediction,
            "baseline": baseline,
            "lower": lower,
            "upper": upper,
            "error": y - prediction,
        })

        mu, cov = update_model(x, y, mu, cov)

        mu_history.append(mu.copy())
        cov_history.append(cov.copy())

    return (
        pd.DataFrame(results),
        np.array(mu_history),
        np.array(cov_history),
    )

def calculate_metrics(results):

    actual = results["actual"]

    adaptive_mae = np.mean(
        np.abs(actual - results["prediction"])
    )

    static_mae = np.mean(
        np.abs(actual - results["static_prediction"])
    )

    baseline_mae = np.mean(
        np.abs(actual - results["baseline"])
    )

    adaptive_rmse = np.sqrt(
        np.mean((actual - results["prediction"]) ** 2)
    )

    coverage = np.mean(
        (actual >= results["lower"])
        & (actual <= results["upper"])
    )

    return {
        "adaptive_mae": adaptive_mae,
        "static_mae": static_mae,
        "baseline_mae": baseline_mae,
        "adaptive_rmse": adaptive_rmse,
        "coverage": coverage,
    }