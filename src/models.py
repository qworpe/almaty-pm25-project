"""Fit ridge variants and compare their paired development forecasts."""

from calendar import isleap
from datetime import date
from math import cos, isfinite, nan, sin, tau
from typing import Mapping

import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.impute import MissingIndicator, SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.baselines import ScoredDay, baseline_forecasts, summarize
from src.data import DAY, Observation
from src.features import ForecastExample, development_examples
from src.metrics import Prediction, linear_quantile, regression_metrics
from src.splits import season

VARIANTS = ("ridge_today", "ridge_history", "ridge_calendar", "ridge_stations")
CALENDAR_VARIANTS = ("ridge_calendar", "ridge_stations")


def ridge_features(
    example: ForecastExample, observations: Mapping[date, Observation], variant: str
) -> tuple[float, ...]:
    """Return features from the target calendar and observed history through the origin."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown ridge variant {variant}")
    if variant == "ridge_today":
        return (example.history[-1],)
    values = example.history
    if variant in CALENDAR_VARIANTS:
        target = example.target_date
        days_in_year = 365 + isleap(target.year)
        angle = tau * (target.timetuple().tm_yday - 1) / days_in_year
        weekdays = tuple(float(target.weekday() == day) for day in range(7))
        values += (sin(angle), cos(angle)) + weekdays
    if variant == "ridge_stations":
        current = observations.get(example.origin)
        previous = observations.get(example.origin - DAY)
        count = current.station_count if current else None
        previous_count = previous.station_count if previous else None
        change = count - previous_count if count is not None and previous_count is not None else nan
        values += (count if count is not None else nan, change)
    return values


def ridge_pipeline(variant: str, alpha: float, seed: int) -> Pipeline:
    numeric_count = 1 if variant == "ridge_today" else 7
    if variant in CALENDAR_VARIANTS:
        numeric_count += 2
    columns = [("numeric", StandardScaler(), list(range(numeric_count)))]
    if variant in CALENDAR_VARIANTS:
        columns.append(("weekday", "passthrough", list(range(9, 16))))
    if variant == "ridge_stations":
        station_columns = [16, 17]
        station_values = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())])
        columns.extend([
            ("station_values", station_values, station_columns),
            ("station_missing", MissingIndicator(features="all"), station_columns),
        ])
    return Pipeline([
        ("features", ColumnTransformer(columns)),
        ("ridge", Ridge(alpha=alpha, solver="svd", random_state=seed)),
    ])


def check_station_training(features: list[tuple[float, ...]]) -> None:
    for column, name in ((-2, "station_count"), (-1, "station_count_change")):
        if not any(isfinite(row[column]) for row in features):
            raise ValueError(f"{name} is entirely missing in the training fold")


def evaluate_ridge(
    observations: dict[date, Observation], dates: dict, options: dict, alphas: list[float], seed: int
) -> tuple[list[dict], dict]:
    """Tune each variant on pooled development errors and summarize paired forecasts."""
    if not alphas or len(alphas) != len(set(alphas)) or any(not isfinite(a) or a <= 0 for a in alphas):
        raise ValueError("ridge alphas must be distinct, finite and positive")
    if dates["history_days"] != 7:
        raise ValueError("the ridge comparison requires seven calendar days of history")
    development = {
        day: observation for day, observation in observations.items() if day <= dates["development_end"]
    }
    who_cutoff = options["who_guideline_ug_m3"]
    candidate_predictions = {(variant, alpha): [] for variant in VARIANTS for alpha in alphas}
    fold_predictions = []
    for examples in development_examples(development, dates):
        training, validation = examples.training, examples.validation
        winter_cutoff = linear_quantile(
            [row.observed for row in training if season(row.target_date) == "DJF"],
            options["winter_quantile"],
        )
        forecasts = {}
        training_targets = [row.observed for row in training]
        for variant in VARIANTS:
            training_features = [ridge_features(row, development, variant) for row in training]
            validation_features = [ridge_features(row, development, variant) for row in validation]
            if variant == "ridge_stations":
                check_station_training(training_features)
            for alpha in alphas:
                model = ridge_pipeline(variant, alpha, seed)
                model.fit(training_features, training_targets)
                predictions = [float(value) for value in model.predict(validation_features)]
                forecasts[variant, alpha] = predictions
                candidate_predictions[variant, alpha].extend(
                    Prediction(row.observed, forecast)
                    for row, forecast in zip(validation, predictions, strict=True)
                )
        fold_predictions.append((examples.fold.year, validation, winter_cutoff, forecasts))

    grid = [
        {"model": variant, "alpha": alpha} | regression_metrics(predictions)
        for (variant, alpha), predictions in candidate_predictions.items()
    ]
    selected = {}
    for variant in VARIANTS:
        selected[variant] = min(
            (row for row in grid if row["model"] == variant),
            key=lambda row: (row["mae"], row["rmse"], -row["alpha"]),
        )["alpha"]

    scoring_dates = {}
    pooled = []
    fold_metrics = []
    for year, validation, winter_cutoff, forecasts in fold_predictions:
        scored = []
        for index, example in enumerate(validation):
            predictions = {
                variant: forecasts[variant, selected[variant]][index] for variant in VARIANTS
            }
            predictions["persistence"] = baseline_forecasts(example.history)["persistence"]
            scored.append(ScoredDay(example, predictions, winter_cutoff))
        scoring_dates[str(year)] = [row.target_date.isoformat() for row in validation]
        pooled.extend(scored)
        fold_metrics.extend(summarize(scored, str(year), who_cutoff, VARIANTS))

    ridge_metrics = summarize(pooled, "pooled", who_cutoff, VARIANTS)
    paired_scores = summarize(pooled, "pooled", who_cutoff, ("persistence",)) + ridge_metrics
    paired = []
    for group in ("overall", "DJF"):
        scores = {
            row["model"]: row for row in paired_scores
            if row["season"] == group and row["metric_group"] == "regression"
        }
        if not scores["persistence"]["n"]:
            continue
        previous = "persistence"
        for variant in VARIANTS:
            paired.append({
                "season": group, "model": variant, "n": scores[variant]["n"],
                "previous": previous,
                "mae_delta_vs_previous": scores[variant]["mae"] - scores[previous]["mae"],
                "mae_delta_vs_persistence": scores[variant]["mae"] - scores["persistence"]["mae"],
                "rmse_delta_vs_persistence": scores[variant]["rmse"] - scores["persistence"]["rmse"],
            })
            previous = variant
    return [row | {"alpha": selected[row["model"]]} for row in ridge_metrics + fold_metrics], {
        "scikit_learn_version": sklearn.__version__,
        "seed": seed,
        "information_policy": options["information_policy"],
        "development_end": dates["development_end"],
        "scoring_dates_by_fold": scoring_dates,
        "alpha_grid_scores": grid,
        "selected_alpha": selected,
        "paired_deltas_ug_m3": paired,
    }
