"""Check how scored dates and exclusions enter the local viewer."""

import json
import re
import unittest
from datetime import date

from src.data import Observation, calendar
from src.reporting import render_demo


class DemoTests(unittest.TestCase):
    def setUp(self):
        start, end = date(2025, 1, 1), date(2025, 1, 3)
        self.config = {
            "dates": {"holdout_start": start, "holdout_end": end, "history_days": 7},
            "source": {"timezone": "Asia/Almaty", "license_url": "https://example.com/terms"},
            "final_evaluation": {
                "primary_model": "ridge_history", "reference_baseline": "persistence", "winter_quantile_ug_m3": 100,
            },
        }
        self.metrics = {"coverage": {
            "scoring_dates": ["2025-01-01", "2025-01-02"], "holdout_target_count": 2,
            "excluded_dates": {"2025-01-03": "absent_target_date"},
        }}
        self.observations = {
            day: Observation(30, 8) for day in calendar(date(2024, 12, 25), date(2024, 12, 31))
        }
        self.observations[start] = Observation(110, None)
        self.observations[date(2025, 1, 2)] = Observation(100, 7)
        self.predictions = [
            {
                "target_date": "2025-01-01", "origin_date": "2024-12-31", "season": "DJF",
                "observed_ug_m3": "110", "origin_station_count": "8",
                "ridge_history": "35", "persistence": "30",
            },
            {
                "target_date": "2025-01-02", "origin_date": "2025-01-01", "season": "DJF",
                "observed_ug_m3": "100", "origin_station_count": "",
                "ridge_history": "45", "persistence": "110",
            },
        ]

    def test_uses_prior_calendar_history_and_strict_winter_event(self):
        html = render_demo(self.config, self.metrics, self.predictions, self.observations)
        payload = re.search(r'<script id="forecast-data" type="application/json">(.*?)</script>', html).group(1)
        days = json.loads(payload)["dates"]
        first = days["2025-01-01"]
        second = days["2025-01-02"]
        self.assertEqual(first["history"], [30] * 7)
        self.assertEqual((first["primary"], first["reference"], first["observed"]), (35, 30, 110))
        self.assertTrue(first["winterEvent"])
        self.assertEqual(second["history"][-1], 110)
        self.assertFalse(second["winterEvent"])
        self.assertIsNone(second["stationCount"])
        self.assertEqual(days["2025-01-03"], {"reason": "absent_target_date"})

    def test_rejects_predictions_inconsistent_with_source(self):
        self.predictions[0]["origin_date"] = "2024-12-30"
        with self.assertRaisesRegex(ValueError, "mismatched prediction row"):
            render_demo(self.config, self.metrics, self.predictions, self.observations)

    def test_rejects_nonpartitioned_dates(self):
        del self.metrics["coverage"]["excluded_dates"]["2025-01-03"]
        with self.assertRaisesRegex(ValueError, "do not partition"):
            render_demo(self.config, self.metrics, self.predictions, self.observations)
