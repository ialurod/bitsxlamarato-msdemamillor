"""
Pipeline d'extracció de característiques
Recull dades de la base de dades i les converteix en un vector numèric preparat per operar amb el model.
"""

import numpy as np

FEATURE_NAMES = (
    "intercept",
    "wellbeing",
    "fatigue",
    "sleep_hours",
    "stress",
    "exercise",
    "temp_max",
    "temp_jump",
    "humidity",
    "pressure",
)

"Els paràmetres següents són escales de referència purament il·lustratives."

FEATURE_MEANS = np.array([
    6.5,
    5,
    7,
    5.0,
    20,
    20.0,
    0.0,
    65.0,
    1013.0,
])

FEATURE_STDS = np.array([
    2.0,
    2,
    1.4,
    2.5,
    60,
    5.0,
    3.0,
    15.0,
    10.0,
])

def standardize(raw_features):
    raw_features = np.asarray(raw_features, dtype=float)
    return (raw_features - FEATURE_MEANS) / FEATURE_STDS

def build_features(daily_log, weather):
    raw_features = [
        daily_log["wellbeing"],
        daily_log["fatigue"],
        daily_log["sleep_hours"],
        daily_log["stress"],
        daily_log["exercise"],
        weather["temp_max"],
        weather["temp_jump"],
        weather["humidity"],
        weather["pressure"],
    ]

    standardized = standardize(raw_features)
    return np.concatenate(([1.0], standardized))