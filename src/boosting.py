"""Select histogram gradient boosting using expanding development folds."""

from datetime import date
from itertools import product

from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from src.baselines import ScoredDay, summarize
from src.data import Observation
from src.features import development_examples
from src.metrics import Prediction, linear_quantile, regression_metrics
from src.models import ridge_features
from src.splits import season

BOOSTING = "hist_gradient_boosting"
FEATURE_VARIANT = "ridge_stations"


def boosting_model(settings: dict, seed: int) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        max_iter=settings["max_iter"],
        learning_rate=settings["learning_rate"],
        max_leaf_nodes=settings["max_leaf_nodes"],
        min_samples_leaf=settings["min_samples_leaf"],
        loss="squared_error",
        early_stopping=False,
        random_state=seed,
    )


def evaluate_boosting(
    observations: dict[date, Observation], dates: dict, options: dict, grid: dict, seed: int,
) -> tuple[list[dict], dict]:
    if dates["history_days"] != 7:
        raise ValueError("the boosting comparison requires seven calendar days of history")
    development = {
        day: observation for day, observation in observations.items() if day <= dates["development_end"]
    }
    settings = [
        {"max_iter": grid["max_iter"], "learning_rate": rate, "max_leaf_nodes": leaves,
         "min_samples_leaf": minimum}
        for rate, leaves, minimum in product(
            grid["learning_rates"], grid["max_leaf_nodes"], grid["min_samples_leaf"],
        )
    ]
    if not settings:
        raise ValueError("the boosting grid is empty")
    candidates = [[] for _ in settings]
    fold_predictions = []
    with threadpool_limits(limits=grid["threads"]):
        for examples in development_examples(development, dates):
            training, validation = examples.training, examples.validation
            cutoff = linear_quantile(
                [row.observed for row in training if season(row.target_date) == "DJF"],
                options["winter_quantile"],
            )
            train_x = [ridge_features(row, development, FEATURE_VARIANT) for row in training]
            train_y = [row.observed for row in training]
            validation_x = [ridge_features(row, development, FEATURE_VARIANT) for row in validation]
            predictions = []
            for parameters, candidate in zip(settings, candidates, strict=True):
                model = boosting_model(parameters, seed)
                model.fit(train_x, train_y)
                forecast = [float(value) for value in model.predict(validation_x)]
                predictions.append(forecast)
                candidate.extend(
                    Prediction(row.observed, value)
                    for row, value in zip(validation, forecast, strict=True)
                )
            fold_predictions.append((examples.fold.year, validation, cutoff, predictions))

    scores = [
        parameters | regression_metrics(candidate)
        for parameters, candidate in zip(settings, candidates, strict=True)
    ]
    # min preserves the prespecified grid order when the comparison keys tie.
    best = min(range(len(scores)), key=lambda index: (
        scores[index]["mae"], scores[index]["rmse"], scores[index]["max_leaf_nodes"],
    ))
    pooled = []
    metrics = []
    scoring_dates = {}
    for year, validation, cutoff, predictions in fold_predictions:
        scored = [
            ScoredDay(row, {BOOSTING: value}, cutoff)
            for row, value in zip(validation, predictions[best], strict=True)
        ]
        pooled.extend(scored)
        metrics.extend(summarize(scored, str(year), options["who_guideline_ug_m3"], (BOOSTING,)))
        scoring_dates[str(year)] = [row.target_date.isoformat() for row in validation]
    metrics = summarize(pooled, "pooled", options["who_guideline_ug_m3"], (BOOSTING,)) + metrics
    return metrics, {
        "feature_variant": FEATURE_VARIANT,
        "loss": "squared_error",
        "early_stopping": False,
        "threads": grid["threads"],
        "grid_scores": scores,
        "selected_settings": settings[best],
        "scoring_dates_by_fold": scoring_dates,
    }
