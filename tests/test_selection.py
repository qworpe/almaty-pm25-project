"""Test boosting selection and the frozen protocol without opening real holdout data."""

import tomllib
import unittest
from datetime import date

from src.baselines import BASELINES
from src.boosting import BOOSTING, boosting_model
from src.data import Observation, calendar
from src.models import VARIANTS
from src.selection import frozen_toml, select_models


class FrozenSelectionTests(unittest.TestCase):
    def test_freeze_uses_only_development_and_round_trips(self):
        days = calendar(date(2019, 1, 1), date(2021, 1, 1))
        observations = {
            day: Observation(20 + index % 13, 2 + index % 5)
            for index, day in enumerate(days)
        }
        gap = date(2020, 6, 10)
        del observations[gap]
        config = {
            "seed": 42,
            "source": {"revision": "fixture", "sha256": "fixture"},
            "dates": {
                "development_end": date(2020, 12, 31), "holdout_start": days[-1],
                "holdout_end": date(2022, 12, 31), "history_days": 7, "first_validation_year": 2020,
            },
            "evaluation": {
                "who_guideline_ug_m3": 15.0, "winter_quantile": 0.95,
                "information_policy": "retrospective",
            },
            "ridge": {"alphas": [0.1]},
            "boosting": {
                "max_iter": 5, "learning_rates": [0.05], "max_leaf_nodes": [7, 15],
                "min_samples_leaf": [15], "threads": 1,
            },
            "final_evaluation": {"worst_winter_days": 20, "winter_cases": 5, "output_dir": "fixture"},
        }
        metrics, selection, frozen = select_models(observations, config)
        observations[days[-1]] = Observation(9999, 9999)
        self.assertEqual(select_models(observations, config), (metrics, selection, frozen))
        self.assertEqual(tomllib.loads(frozen_toml(frozen)), frozen)
        self.assertEqual(frozen["dates"]["holdout_start"], date(2021, 1, 1))
        self.assertEqual(frozen["final_evaluation"]["winter_quantile_ug_m3"], 32.0)
        self.assertIn(frozen["final_evaluation"]["primary_model"], VARIANTS + (BOOSTING,))
        self.assertIn(frozen["final_evaluation"]["reference_baseline"], BASELINES)
        self.assertFalse(frozen["final_evaluation"]["weather_enabled"])
        dates = selection["development_scoring_dates_by_fold"]["2020"]
        self.assertEqual(len(dates), 358)
        self.assertNotIn(gap.isoformat(), dates)
        self.assertTrue(all(day < days[-1].isoformat() for day in dates))
        self.assertEqual(len(selection["boosting"]["grid_scores"]), 2)
        model = boosting_model(frozen["boosting"], frozen["seed"])
        self.assertFalse(model.early_stopping)
        self.assertEqual(model.max_iter, 5)
