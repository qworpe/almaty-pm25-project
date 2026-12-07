"""Exercise frozen scoring, availability and winter diagnostics on synthetic data."""

import tomllib
import unittest
from datetime import date
from pathlib import Path

from src.analysis import holdout_metrics, network_sensitivity, score_holdout, winter_cases
from src.baselines import ScoredDay
from src.cases import render_cases
from src.data import Observation, calendar
from src.features import ForecastExample


class HoldoutTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        self.config = tomllib.loads((root / "configs/frozen.toml").read_text())
        self.config["dates"]["holdout_end"] = date(2024, 1, 20)
        self.config["boosting"]["max_iter"] = 5
        self.observations = {
            day: Observation(20 + i % 11, 3 + i % 2)
            for i, day in enumerate(calendar(date(2023, 11, 1), date(2024, 1, 20)))
        }

    def test_future_values_only_affect_subsequent_forecasts(self):
        days, coverage = score_holdout(self.observations, self.config)
        origin_boundary = date(2024, 1, 1)
        original = days[0]
        self.assertEqual(original.example.origin, date(2023, 12, 31))
        self.assertEqual(coverage["last_training_target"], original.example.origin)
        self.assertEqual(coverage["holdout_target_count"], 20)
        self.assertTrue(all(set(day.forecasts) == set(original.forecasts) for day in days))
        self.assertEqual(len(original.forecasts), 8)

        self.observations[origin_boundary] = Observation(500, 101)
        changed, changed_coverage = score_holdout(self.observations, self.config)
        self.assertEqual(original.forecasts, changed[0].forecasts)
        self.assertEqual(original.winter_cutoff, changed[0].winter_cutoff)
        self.assertNotEqual(original.example.observed, changed[0].example.observed)
        self.assertEqual(changed[1].forecasts["persistence"], 500)
        self.assertEqual(coverage, changed_coverage)

    def test_missing_calendar_day_excludes_common_targets(self):
        del self.observations[date(2024, 1, 3)]
        days, coverage = score_holdout(self.observations, self.config)
        self.assertEqual(coverage["excluded_dates"]["2024-01-03"], "absent_target_date")
        self.assertEqual(coverage["excluded_dates"]["2024-01-10"], "incomplete_pm25_history")
        self.assertEqual(coverage["holdout_target_count"], 12)
        self.assertEqual(days[2].example.target_date, date(2024, 1, 11))

    def test_undefined_winter_success_is_distinct_from_no_improvement(self):
        days, coverage = score_holdout(self.observations, self.config)
        metrics = holdout_metrics(days, coverage, self.config)
        winter = metrics["success_criteria"]["winter_high_event_mae"]
        self.assertEqual(winter["n"], 0)
        self.assertIsNone(winter["improved"])
        self.assertEqual(metrics["winter_case_coverage"]["selected"], 0)
        self.assertTrue(metrics["winter_periods"][0]["partial"])
        table, panels = render_cases(days, self.observations, self.config)
        self.assertIn("No holdout winter day exceeded the frozen threshold of 168.86 µg/m³.", table)
        self.assertIn("ranked worst-day comparison", panels)
        self.assertNotIn("| Rank |", table)
        self.assertNotIn('id="case-1"', panels)

    def test_winter_ranking_and_panels(self):
        early, late, equality = calendar(date(2024, 1, 8), date(2024, 1, 10))
        def day(target, observed):
            return ScoredDay(
                ForecastExample(target, (30,) * 7, observed),
                {"ridge_history": 50, "persistence": 30},
                100,
            )

        days = [day(late, 150), day(equality, 100), day(early, 150)]
        selected = winter_cases(days, "ridge_history", 5)
        self.assertEqual([case.example.target_date for case in selected], [early, late])
        table, panels = render_cases(days, self.observations, self.config)
        self.assertIn("2 of 5 requested cases", table)
        self.assertIn(f"| 1 | [{early}](panels.html#case-1)", table)
        self.assertIn("underpredicted by 100.00 µg/m³", panels)
        self.assertNotIn('id="case-3"', panels)

    def test_network_sensitivity_handles_unknown_counts_and_strict_threshold(self):
        dates = calendar(date(2024, 1, 8), date(2024, 1, 10))
        days = [
            ScoredDay(ForecastExample(day, (30,) * 7, observed), {"persistence": 30}, 100)
            for day, observed in zip(dates, [150, 100, 130], strict=True)
        ]
        observations = {day: Observation(30, 5) for day in calendar(date(2024, 1, 1), dates[-1])}
        observations[dates[1]] = Observation(30, None)
        rows = network_sensitivity(days, observations)
        overlap = rows[0]
        self.assertEqual((overlap["n"], overlap["known_count_days"], overlap["changed_days"]), (2, 1, 0))
        self.assertEqual(rows[1]["missing_count_days"], 1)
        stable_winter, = [
            row for row in rows if row["analysis"] == "regime_scores"
            and row["group"] == "DJF" and row["regime"] == "stable_count"
        ]
        self.assertEqual((stable_winter["n"], stable_winter["winter_event_support"], stable_winter["fn"]), (1, 1, 1))
