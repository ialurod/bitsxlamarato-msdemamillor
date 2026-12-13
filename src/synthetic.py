import numpy as np

from src.features import build_features, FEATURE_NAMES
from src.weather import fetch_historical_weather, parse_daily
from datetime import date, timedelta

"""
Pesos reals subjacents del pacient sintètic, que representen com cada característica afecta la probabilitat.
"""
POPULATION_MEANS = np.array([
    6.2,
     0.6,
    -0.5,
     0.8,
    -0.3,
     0.2,
    -0.8,
    -0.4,
    -0.1,
     0.0,
])

assert len(POPULATION_MEANS) == len(FEATURE_NAMES)

POPULATION_STDS = np.array([
    0.8,
    0.15,
    0.3,
    0.4,
    0.4,
    0.4,
    0.6,
    0.4,
    0.3,
    0.2,
])

"""
Genera un estil de vida
"""
def generate_patient_weights(rng):
    weights = rng.normal(
        POPULATION_MEANS,
        POPULATION_STDS
    )

    weights[1] = np.clip(weights[1], 0, 0.9)

    return weights

def generate_lifestyle(rng):
    return {
        "sleep_hours": np.clip(
            rng.normal(7.0, 1.0), 3, 10
        ),
        "stress": np.clip(
            rng.normal(5.0, 1.5), 1, 10
        ),
        "exercise": np.clip(
            rng.normal(20, 60), 0, 120
        ),
    }

def generate_weather(start_date, n_days=60):
    start = date.fromisoformat(start_date)
    end = start + timedelta(days=n_days-1)

    previous_day = start - timedelta(days=1)

    weather = fetch_historical_weather(
        previous_day.isoformat(),
        end.isoformat()
    )

    rows = parse_daily(weather, date.today())

    rows = rows[1:]

    assert len(rows) == n_days

    return rows

def generate_wellbeing(x, rng, true_weights):
    noise = rng.normal(0, 0.8)

    wellbeing = x @ true_weights + noise

    return float(np.clip(wellbeing, 1, 9.5))

def generate_fatigue(wellbeing, sleep, exercise, rng):
    noise = rng.normal(0, 1.0)
    fatigue = 5 - 0.3 * (wellbeing - 6.5) - 0.5 * (sleep - 7.0) - 0.3 * ((exercise - 20.0) / 60.0) + noise
    return float(np.clip(fatigue, 1, 9.5))

def initialize_patient(rng):
    wellbeing = 7.0

    lifestyle = generate_lifestyle(rng)

    fatigue = generate_fatigue(
         wellbeing,
         lifestyle["sleep_hours"],
         lifestyle["exercise"],
         rng
    )

    return {
         "wellbeing": wellbeing,
         "fatigue": fatigue,
         **lifestyle
    }

def generate_next_day(
    current_day,
    next_weather,
    rng,
    true_weights
):
    x = build_features(current_day, next_weather)

    wellbeing = generate_wellbeing(
        x, rng, true_weights
    )

    lifestyle = generate_lifestyle(rng)

    fatigue = generate_fatigue(
        wellbeing,
        lifestyle["sleep_hours"],
        lifestyle["exercise"],
        rng
    )

    return {
        "wellbeing": wellbeing,
        "fatigue": fatigue,
        **lifestyle
    }

def simulate_patient(weather, seed=42):

    rng = np.random.default_rng(seed)

    true_weights = generate_patient_weights(rng)

    records = []

    current_day = initialize_patient(rng)

    for i in range(len(weather)):

        if i > 0:
            current_day = generate_next_day(
                current_day,
                weather[i],
                rng,
                true_weights
            )

        record = {
            **current_day,
            **weather[i]
        }

        records.append(record)

    return records, true_weights