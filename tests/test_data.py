"""Offline tests for the audit and its date accounting."""

import csv
import gzip
import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.data import HEADER, calendar, concentration_history, continuity, read_archive, station_history
from src.pipeline import checked_archive


class DataAuditTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "daily.csv.gz"

    def write_rows(self, *rows, header=HEADER):
        with gzip.open(self.path, "wt", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)

    @staticmethod
    def row(day, pm25="12.5", stations="4"):
        return (day, pm25, "12.5", "10", "15", "", "2", stations)

    def test_header_and_canonical_mapping(self):
        self.write_rows(self.row("2024-02-29"))
        observations, quality = read_archive(self.path)
        result = observations[date(2024, 2, 29)]
        self.assertEqual(result.pm25_ug_m3, 12.5)
        self.assertEqual(result.station_count, 4)
        self.assertEqual(quality["canonical_mapping"]["value_ugm3"], "pm25_ug_m3")
        self.assertEqual(quality["missing_fields"]["std_cluster"], 1)
        self.write_rows(header=("day", "value"))
        with self.assertRaisesRegex(ValueError, "header"):
            read_archive(self.path)

    def test_missing_fields_invalid_values_and_identical_duplicates(self):
        first = self.row("2024-02-28", "NaN", "-1")
        self.write_rows(first, first, self.row("2024-02-29", "", "2.5"))
        observations, quality = read_archive(self.path)
        self.assertEqual(quality["raw_rows"], 3)
        self.assertEqual(quality["identical_duplicate_rows"], 1)
        self.assertEqual(quality["missing_fields"]["value_ugm3"], 1)
        self.assertEqual(quality["invalid_numeric_fields"]["value_ugm3"], 2)
        self.assertEqual(quality["invalid_numeric_fields"]["n_stations"], 3)
        self.assertIsNone(observations[date(2024, 2, 28)].station_count)

    def test_conflicting_duplicates_are_rejected(self):
        self.write_rows(self.row("2024-02-28"), self.row("2024-02-28", "9"))
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            read_archive(self.path)

    def test_gap_breaks_input_history_and_station_run(self):
        self.write_rows(*(self.row(f"2024-{day}") for day in ("02-27", "02-28", "03-01", "03-02")))
        observations, _ = read_archive(self.path)
        days = calendar(date(2024, 2, 27), date(2024, 3, 2))
        coverage = continuity(days, observations, history_days=1)
        self.assertEqual(coverage["absent_dates"], ["2024-02-29"])
        self.assertEqual(coverage["dates_with_valid_target_and_history"], 2)
        stations = station_history(days, observations, examples=5)
        self.assertEqual(stations["number_of_constant_count_runs"], 2)
        self.assertEqual(stations["number_of_nonzero_consecutive_count_changes"], 0)

    def test_concentration_diagnostics_exclude_holdout(self):
        self.write_rows(self.row("2023-12-31"), self.row("2024-01-01", "100"))
        observations, _ = read_archive(self.path)
        result = concentration_history(observations, date(2023, 12, 31), examples=5)
        self.assertEqual(result["summary_ug_m3"]["max"], 12.5)
        self.assertEqual(result["largest_absolute_consecutive_changes"], [])

    def test_cached_checksum_mismatch_fails_without_downloading(self):
        self.write_rows(self.row("2024-02-29"))
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            checked_archive({"cache_path": str(self.path), "sha256": "incorrect"})


if __name__ == "__main__":
    unittest.main()
