"""Test chronological boundaries, forecasts and metric calculations offline."""

import unittest
from datetime import date, timedelta
from math import sqrt

from src.baselines import BASELINES, baseline_forecasts, evaluate_baselines
from src.data import Observation, calendar
from src.features import build_examples, pm25_history
from src.metrics import (
    Prediction, ThresholdPrediction, event_metrics, linear_quantile, regression_metrics,
)
from src.splits import development_folds, season


class EvaluationTests(unittest.TestCase):
    def test_expanding_folds_and_leap_day(self):
        first = date(2017, 3, 22)
        holdout = date(2024, 1, 1)
        folds = development_folds(first, holdout - timedelta(days=1), holdout, 2020)
        self.assertEqual([fold.year for fold in folds], [2020, 2021, 2022, 2023])
        for fold in folds:
            self.assertEqual(fold.train_start, first)
            self.assertEqual(fold.train_end + timedelta(days=1), fold.validation_start)
            self.assertLess(fold.validation_end, holdout)
        for earlier, later in zip(folds[:-1], folds[1:], strict=True):
            self.assertLess(earlier.train_end, later.train_end)
            self.assertEqual(earlier.validation_end + timedelta(days=1), later.validation_start)
        self.assertIn(date(2020, 2, 29), folds[0].validation_dates())

    def test_history_uses_calendar_dates_and_only_information_through_origin(self):
        days = calendar(date(2020, 2, 23), date(2020, 3, 1))
        observed = {day: Observation(float(index), 2) for index, day in enumerate(days, 1)}
        target = days[-1]
        rows, excluded = build_examples(observed, [target], 7)
        self.assertEqual(excluded, {})
        self.assertEqual(rows[0].origin, date(2020, 2, 29))
        self.assertEqual(rows[0].history, tuple(range(1, 8)))
        forecasts = baseline_forecasts(rows[0].history)
        self.assertEqual(forecasts, dict(zip(BASELINES, (7, 4, 1), strict=True)))
        observed[target] = Observation(999, 2)
        self.assertEqual(baseline_forecasts(pm25_history(observed, rows[0].origin, 7)), forecasts)
        del observed[date(2020, 2, 26)]
        self.assertEqual(build_examples(observed, [target], 7), ([], {target: "incomplete_pm25_history"}))

    def test_regression_and_event_metrics(self):
        rows = [Prediction(5, 7), Prediction(11, 15)]
        self.assertEqual(regression_metrics(rows), {"n": 2, "mae": 3, "rmse": sqrt(10)})
        self.assertEqual(regression_metrics([]), {"n": 0, "mae": None, "rmse": None})
        labeled = [
            ThresholdPrediction(Prediction(11, 13), 10),
            ThresholdPrediction(Prediction(10, 13), 10),
            ThresholdPrediction(Prediction(11, 10), 10),
            ThresholdPrediction(Prediction(10, 10), 10),
        ]
        self.assertEqual(event_metrics(labeled), {
            "n": 4, "event_support": 2, "tp": 1, "fp": 1, "fn": 1, "tn": 1,
            "precision": 0.5, "recall": 0.5, "f1": 0.5,
        })
        undefined = event_metrics([labeled[-1]])
        self.assertEqual([undefined[key] for key in ("precision", "recall", "f1")], [None] * 3)
        self.assertEqual(linear_quantile([30, 10, 20], 0.75), 25)
        self.assertEqual(season(date(2020, 12, 1)), "DJF")

    def test_shared_support_and_no_holdout_or_validation_threshold_leakage(self):
        days = calendar(date(2019, 1, 1), date(2021, 1, 1))
        observed = {day: Observation(20, None) for day in days}
        gap = date(2020, 6, 10)
        del observed[gap]
        dates = {
            "development_end": date(2020, 12, 31), "holdout_start": days[-1],
            "holdout_end": date(2022, 12, 31), "first_validation_year": 2020, "history_days": 7,
        }
        options = {"information_policy": "retrospective", "who_guideline_ug_m3": 15, "winter_quantile": 0.95}
        metrics, coverage = evaluate_baselines(observed, dates, options)
        fold = coverage["folds"][0]
        self.assertEqual(fold["winter_threshold_ug_m3"], 20)
        self.assertEqual(fold["validation_eligible"], 366 - 8)
        self.assertEqual(fold["excluded_validation_dates"][gap.isoformat()], "absent_target_date")
        self.assertEqual(len(fold["scoring_dates"]), 366 - 8)
        self.assertEqual(
            [(row["model"], row["n"]) for row in metrics
             if row["fold"] == "pooled" and row["season"] == "overall"
             and row["metric_group"] == "regression"],
            [(model, 366 - 8) for model in BASELINES],
        )
        observed[days[-1]] = Observation(1000, 2)
        self.assertEqual(evaluate_baselines(observed, dates, options), (metrics, coverage))
        observed[date(2020, 1, 1)] = Observation(1000, 2)
        _, changed = evaluate_baselines(observed, dates, options)
        self.assertEqual(changed["folds"][0]["winter_threshold_ug_m3"], 20)
