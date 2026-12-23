from pathlib import Path

import numpy as np
import pandas as pd
from psycopg import Connection
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from src.config import SEED, TEST_START, YEAR

TARGETS = ("orders", "items")
SLOT = ["branch", "weekday", "hour"]
VALIDATION_START = f"{YEAR}-07-01"
MODELS = ("eight_week_mean", "hist_gradient_boosting")


def forecast(conn: Connection, directory: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = conn.execute("""
        WITH units AS (
            SELECT branch, date, hour, SUM(quantity) AS items
            FROM v_sales_lines GROUP BY branch, date, hour
        )
        SELECT h.branch, h.date, h.hour, h.orders, COALESCE(u.items, 0)
        FROM v_hourly h LEFT JOIN units u USING (branch, date, hour)
        ORDER BY h.branch, h.date, h.hour
    """).fetchall()
    return fit_forecast(pd.DataFrame(rows, columns=["branch", "date", "hour", *TARGETS]), directory)


def predict(model: str, training: pd.DataFrame, slots: pd.DataFrame, cutoff: pd.Timestamp) -> dict[str, np.ndarray]:
    if model == "eight_week_mean":
        recent = training.loc[training.date >= cutoff - pd.Timedelta(weeks=8)]
        means = recent.groupby(SLOT)[list(TARGETS)].mean()
        matched = slots.join(means, on=SLOT)
        return {target: matched[target].to_numpy() for target in TARGETS}
    branch_codes = {"A": 0, "B": 1, "C": 2}
    train_features = training[SLOT].assign(branch=training.branch.map(branch_codes))
    future_features = slots.assign(branch=slots.branch.map(branch_codes))
    predictions = {}
    with threadpool_limits(limits=1):
        for target in TARGETS:
            estimator = HistGradientBoostingRegressor(random_state=SEED, early_stopping=False)
            estimator.fit(train_features, training[target])
            predictions[target] = np.maximum(0, estimator.predict(future_features))
    return predictions


def score(phase: str, model: str, actual: pd.DataFrame, predictions: dict[str, np.ndarray]) -> list[tuple]:
    scores = []
    for target, predicted in predictions.items():
        errors = np.abs(actual[target].to_numpy() - predicted)
        scores.append((model, target, errors.mean(), errors.sum() / actual[target].sum(), phase))
    return scores


def fit_forecast(frame: pd.DataFrame, directory: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    frame = frame.assign(date=pd.to_datetime(frame.date))
    frame["weekday"] = frame.date.dt.day_of_week
    validation_start, test_start = pd.Timestamp(VALIDATION_START), pd.Timestamp(TEST_START)
    training = frame.loc[frame.date < validation_start]
    validation = frame.loc[(frame.date >= validation_start) & (frame.date < test_start)]
    scores = [row for model in MODELS for row in score(
        "validation", model, validation, predict(model, training, validation[SLOT], validation_start))]
    columns = ["model", "target", "mae", "wape", "phase"]
    winner = pd.DataFrame(scores, columns=columns).groupby("model").wape.mean().idxmin()

    # Freeze the winner before refitting and reading any test outcomes.
    test = frame.loc[frame.date >= test_start].copy()
    predictions = predict(winner, frame.loc[frame.date < test_start], test[SLOT], test_start)
    scores.extend(score("test", winner, test, predictions))
    metrics = pd.DataFrame(scores, columns=columns)
    metrics["selected"] = metrics.model == winner
    for target in TARGETS:
        test[f"forecast_{target}"] = predictions[target]
    # Retain the published schema. Only the selected model forecasts the holdout.
    for name in MODELS:
        for target in TARGETS:
            test[f"{name}_{target}"] = predictions[target] if name == winner else np.nan
    test = test.rename(columns={target: f"actual_{target}" for target in TARGETS}).drop(columns="weekday")
    test["model"] = winner
    directory.mkdir(parents=True, exist_ok=True)
    test.to_csv(directory / "forecast_vs_actual.csv", index=False)
    return test, metrics
