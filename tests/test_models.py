"""Check ridge feature alignment, train-only preprocessing and paired splits."""

import unittest
from datetime import date, timedelta
from math import cos, nan, sin, tau

from src.baselines import evaluate_baselines
from src.data import Observation, calendar
from src.features import ForecastExample
from src.models import VARIANTS, check_station_training, evaluate_ridge, ridge_features, ridge_pipeline


class RidgeEvaluationTests(unittest.TestCase):
    def test_calendar_and_station_features_stop_at_the_origin(self):
        target = date(2020, 2, 29)
        example = ForecastExample(target, tuple(range(1, 8)), 100)
        observations = {
            target - timedelta(days=2): Observation(6, 8),
            target - timedelta(days=1): Observation(7, 10),
            target: Observation(100, 99),
        }
        angle = tau * 59 / 366
        self.assertEqual(ridge_features(example, observations, "ridge_today"), (7,))
        self.assertEqual(ridge_features(example, observations, "ridge_history"), example.history)
        features = ridge_features(example, observations, "ridge_stations")
        self.assertEqual(features[:9], example.history + (sin(angle), cos(angle)))
        self.assertEqual(features[9:16], (0, 0, 0, 0, 0, 1, 0))
        self.assertEqual(features[16:], (10, 2))
        observations[target] = Observation(1000, 1000)
        self.assertEqual(ridge_features(example, observations, "ridge_stations"), features)

    def test_scaler_and_medians_are_fit_on_training_only(self):
        base = tuple(range(16))
        training = [base + (2, -1), base + (4, 1), base + (nan, 2)]
        validation = [base + (100, nan)]
        pipeline = ridge_pipeline("ridge_stations", alpha=1, seed=42)
        pipeline.fit(training, [10, 20, 30])
        pipeline.predict(validation)
        transformer = pipeline.named_steps["features"]
        imputer = transformer.named_transformers_["station_values"].named_steps["impute"]
        scaler = transformer.named_transformers_["station_values"].named_steps["scale"]
        self.assertEqual(imputer.statistics_.tolist(), [3, 1])
        self.assertEqual(scaler.mean_[0], 3)
        self.assertEqual(transformer.transform(validation)[0, -2:].tolist(), [0, 1])
        with self.assertRaisesRegex(ValueError, "station_count_change is entirely missing"):
            check_station_training([base + (2, nan)])

    def test_ridge_shares_dates_with_baselines_and_ignores_holdout(self):
        days = calendar(date(2019, 1, 1), date(2021, 1, 1))
        observations = {
            day: Observation(20 + index % 13, 2 + index % 5)
            for index, day in enumerate(days)
        }
        del observations[date(2020, 6, 10)]
        dates = {
            "development_end": date(2020, 12, 31), "holdout_start": days[-1],
            "holdout_end": date(2022, 12, 31), "history_days": 7, "first_validation_year": 2020,
        }
        options = {"who_guideline_ug_m3": 15, "winter_quantile": 0.95, "information_policy": "retrospective"}
        _, coverage = evaluate_baselines(observations, dates, options)
        rows, selection = evaluate_ridge(observations, dates, options, [0.1, 1.0], seed=42)
        self.assertEqual(selection["scoring_dates_by_fold"]["2020"], [
            day.isoformat() for day in coverage["folds"][0]["scoring_dates"]
        ])
        self.assertEqual(len(selection["alpha_grid_scores"]), 2 * len(VARIANTS))
        self.assertTrue(all(score["n"] == 358 for score in selection["alpha_grid_scores"]))
        observations[days[-1]] = Observation(9999, 9999)
        self.assertEqual(evaluate_ridge(observations, dates, options, [0.1, 1.0], seed=42), (rows, selection))
