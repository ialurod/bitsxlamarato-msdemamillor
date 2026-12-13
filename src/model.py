import numpy as np

from src.features import FEATURE_NAMES

PRIOR_MEANS = np.array([
     6.5,
     0.6,
    -0.5,
     0.7,
    -0.3,
     0.0,
    -0.3,
    -0.6,
     0.0,
     0.0,
])

PRIOR_STDS = np.array([
    2.0,
    0.5,
    0.5,
    0.5,
    0.5,
    0.7,
    0.7,
    0.5,
    0.5,
    0.5,
])

def initialize_model():
    mu = PRIOR_MEANS.copy()

    cov = np.diag(PRIOR_STDS ** 2)

    return mu, cov

def predict(x, mu):
    return float(x @ mu)

NOISE_VAR = 1.0 ** 2

def predict_uncertainty(x, cov):
    variance = x @ cov @ x + NOISE_VAR

    return float(np.sqrt(variance))

def prediction_interval(x, mu, cov):
    mean = predict(x, mu)

    std = predict_uncertainty(x, cov)

    lower = mean - 1.96 * std
    upper = mean + 1.96 * std

    return (
        float(np.clip(mean, 1, 9.5)),
        float(np.clip(lower, 1, 9.5)),
        float(np.clip(upper, 1, 9.5)),
    )


def update_model(x, y, mu, cov):
    prediction = predict(x, mu)

    if (y >= 9.5 and prediction >= 9.5) or (y <= 1.0 and prediction <= 1.0):
        return mu, cov

    error = y - prediction

    predictive_variance = x @ cov @ x + NOISE_VAR

    gain = (cov @ x) / predictive_variance

    new_mu = mu + gain * error

    cov_new = cov - np.outer(gain, x @ cov)

    return new_mu, cov_new