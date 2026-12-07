"""Shared regression and threshold scores."""

from dataclasses import dataclass
from math import sqrt
from statistics import mean


@dataclass(frozen=True)
class Prediction:
    observed: float
    forecast: float


@dataclass(frozen=True)
class ThresholdPrediction:
    prediction: Prediction
    cutoff: float


def regression_metrics(predictions: list[Prediction]) -> dict:
    if not predictions:
        return {"n": 0, "mae": None, "rmse": None}
    errors = [row.forecast - row.observed for row in predictions]
    return {
        "n": len(errors),
        "mae": mean(abs(error) for error in errors),
        "rmse": sqrt(mean(error ** 2 for error in errors)),
    }


def event_metrics(predictions: list[ThresholdPrediction]) -> dict:
    tp = fp = fn = tn = 0
    for row in predictions:
        actual = row.prediction.observed > row.cutoff
        predicted = row.prediction.forecast > row.cutoff
        tp += actual and predicted
        fp += not actual and predicted
        fn += actual and not predicted
        tn += not actual and not predicted
    predicted_events = tp + fp
    actual_events = tp + fn
    f1_denominator = 2 * tp + fp + fn
    return {
        "n": len(predictions), "event_support": actual_events,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": tp / predicted_events if predicted_events else None,
        "recall": tp / actual_events if actual_events else None,
        "f1": 2 * tp / f1_denominator if f1_denominator else None,
    }


def linear_quantile(values: list[float], probability: float) -> float:
    """Interpolate linearly between neighboring order statistics."""
    if not values or not 0 <= probability <= 1:
        raise ValueError("quantile needs observations and a probability between zero and one")
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (position - lower) * (ordered[upper] - ordered[lower])
