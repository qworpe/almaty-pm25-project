"""Evaluate simple one-day-ahead forecasts on shared development dates."""

from dataclasses import dataclass
from datetime import date
from statistics import mean

from src.data import Observation
from src.features import ForecastExample, build_examples, development_examples
from src.metrics import (
    Prediction,
    ThresholdPrediction,
    event_metrics,
    linear_quantile,
    regression_metrics,
)
from src.splits import season

BASELINES = ("persistence", "seven_day_mean", "weekly_seasonal_naive")


def baseline_forecasts(history: tuple[float, ...]) -> dict[str, float]:
    if len(history) != 7:
        raise ValueError("the baseline comparison requires seven calendar days of history")
    return dict(zip(BASELINES, (history[-1], mean(history), history[0]), strict=True))


@dataclass(frozen=True)
class ScoredDay:
    example: ForecastExample
    forecasts: dict[str, float]
    winter_cutoff: float


def summarize(
    days: list[ScoredDay], fold: str, who_cutoff: float, models: tuple[str, ...] = BASELINES
) -> list[dict]:
    rows = []
    for model in models:
        pairs = [
            (season(day.example.target_date), Prediction(day.example.observed, day.forecasts[model]), day.winter_cutoff)
            for day in days
        ]
        for group in ("overall", "DJF", "MAM", "JJA", "SON"):
            selected = [pair for pair in pairs if group == "overall" or pair[0] == group]
            key = {"fold": fold, "model": model, "season": group}
            rows.append(key | {
                "metric_group": "regression", "threshold": "",
            } | regression_metrics([prediction for _, prediction, _ in selected]))
            if group not in ("overall", "DJF"):
                continue
            for threshold in ("who_guideline", "development_winter_quantile"):
                labeled = [
                    ThresholdPrediction(prediction, who_cutoff if threshold == "who_guideline" else winter_cutoff)
                    for _, prediction, winter_cutoff in selected
                ]
                rows.append(key | {
                    "metric_group": "event", "threshold": threshold,
                } | event_metrics(labeled))
                if group == "DJF":
                    rows.append(key | {
                        "metric_group": "event_conditioned_regression", "threshold": threshold,
                    } | regression_metrics([
                        row.prediction for row in labeled if row.prediction.observed > row.cutoff
                    ]))
    return rows


def evaluate_baselines(observations: dict[date, Observation], dates: dict, options: dict) -> tuple[list[dict], dict]:
    """Build folds first, then score observations up to development end only."""
    development_end = dates["development_end"]
    development = {
        day: observation for day, observation in observations.items() if day <= development_end
    }
    all_days = []
    coverage = []
    rows = []
    for examples in development_examples(development, dates):
        fold = examples.fold
        training, validation = examples.training, examples.validation
        excluded = examples.excluded_validation
        training_winter = [day.observed for day in training if season(day.target_date) == "DJF"]
        cutoff = linear_quantile(training_winter, options["winter_quantile"])
        scored = [
            ScoredDay(example, baseline_forecasts(example.history), cutoff) for example in validation
        ]
        all_days.extend(scored)
        rows.extend(summarize(scored, str(fold.year), options["who_guideline_ug_m3"]))
        coverage.append({
            "year": fold.year,
            "training_start": fold.train_start,
            "training_end": fold.train_end,
            "first_validation_issue_local_date": fold.validation_start,
            "last_available_observation_date_at_first_origin": fold.train_end,
            "training_calendar_days": len(fold.training_dates()),
            "training_eligible": len(training),
            "training_djf_eligible": len(training_winter),
            "validation_start": fold.validation_start,
            "validation_end": fold.validation_end,
            "validation_eligible": len(validation),
            "winter_threshold_ug_m3": cutoff,
            "scoring_dates": [row.example.target_date for row in scored],
            "excluded_validation_dates": {day.isoformat(): reason for day, reason in excluded.items()},
        })
    all_training, _ = build_examples(development, sorted(development), dates["history_days"])
    overall = summarize(all_days, "pooled", options["who_guideline_ug_m3"])
    best = min(
        (row for row in overall if row["season"] == "overall" and row["metric_group"] == "regression"),
        key=lambda row: (row["mae"], row["rmse"], BASELINES.index(row["model"])),
    )
    return overall + rows, {
        "information_policy": options["information_policy"],
        "development_end": development_end,
        "holdout_start": dates["holdout_start"],
        "holdout_end": dates["holdout_end"],
        "history_days": dates["history_days"],
        "who_guideline_ug_m3": options["who_guideline_ug_m3"],
        "winter_quantile": options["winter_quantile"],
        "pooled_development_winter_threshold_ug_m3": linear_quantile(
            [row.observed for row in all_training if season(row.target_date) == "DJF"],
            options["winter_quantile"],
        ),
        "pooled_scoring_dates": len(all_days),
        "strongest_baseline_by_development_mae": best["model"],
        "folds": coverage,
    }
