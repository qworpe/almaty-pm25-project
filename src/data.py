"""Read and inspect the pinned Almaty daily export."""

import csv
import gzip
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import median, quantiles

HEADER = (
    "date", "value_ugm3", "median_value", "min_cluster", "max_cluster",
    "std_cluster", "n_clusters", "n_stations",
)
MAPPING = {"date": "date", "value_ugm3": "pm25_ug_m3", "n_stations": "station_count"}
DAY = timedelta(days=1)


@dataclass(frozen=True)
class Observation:
    pm25_ug_m3: float | None
    station_count: int | None


def parse_number(raw: str, integer: bool) -> int | float:
    """Parse a finite, nonnegative value of the declared type."""
    value = int(raw) if integer else float(raw)
    if not math.isfinite(value) or value < 0:
        raise ValueError("expected a finite, nonnegative value")
    return value


def read_archive(path: Path) -> tuple[dict[date, Observation], dict]:
    """Validate the CSV and preserve missingness in the canonical fields."""
    observations = {}
    raw_by_day = {}
    missing, invalid = Counter(), Counter()
    raw_rows = duplicate_rows = zero_station_values = 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        if next(reader, None) != list(HEADER):
            raise ValueError("unexpected daily PM2.5 CSV header")
        for row in reader:
            raw_rows += 1
            if len(row) != len(HEADER) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[0]):
                raise ValueError(f"invalid row width or ISO date at line {reader.line_num}")
            day = date.fromisoformat(row[0])
            duplicate = day in raw_by_day
            if duplicate and raw_by_day[day] != row:
                raise ValueError(f"conflicting duplicate date {day}")
            duplicate_rows += duplicate
            raw_by_day[day] = row
            parsed = {}
            for field, raw in zip(HEADER[1:], row[1:], strict=True):
                if not raw.strip():
                    missing[field] += 1
                    continue
                try:
                    parsed[field] = parse_number(raw, field.startswith("n_"))
                except (ValueError, OverflowError):
                    invalid[field] += 1
            pm25 = parsed.get("value_ugm3")
            count = parsed.get("n_stations")
            if not duplicate:
                observations[day] = Observation(pm25, count)
                zero_station_values += pm25 is not None and count == 0
    if not observations:
        raise ValueError("archive contains no dated observations")
    return observations, {
        "raw_rows": raw_rows,
        "identical_duplicate_rows": duplicate_rows,
        "header": list(HEADER),
        "canonical_mapping": MAPPING,
        "missing_fields": dict.fromkeys(HEADER, 0) | dict(missing),
        "invalid_numeric_fields": dict.fromkeys(HEADER[1:], 0) | dict(invalid),
        "valid_pm25_with_zero_stations_dates": zero_station_values,
        "valid_pm25_with_missing_or_invalid_station_count_dates": sum(
            obs.pm25_ug_m3 is not None and obs.station_count is None
            for obs in observations.values()
        ),
    }


def calendar(start: date, end: date) -> list[date]:
    return [start + offset * DAY for offset in range((end - start).days + 1)]


def continuity(days: list[date], observations: dict, history_days: int) -> dict:
    """Count structural coverage without constructing features or inspecting target magnitudes."""
    eligible = valid_targets = 0
    absent = []
    for day in days:
        if day not in observations:
            absent.append(day.isoformat())
            continue
        if observations[day].pm25_ug_m3 is None:
            continue
        valid_targets += 1
        eligible += all(
            previous in observations and observations[previous].pm25_ug_m3 is not None
            for previous in calendar(day - history_days * DAY, day - DAY)
        )
    return {
        "calendar_days": len(days),
        "present_dates": len(days) - len(absent),
        "absent_dates": absent,
        "valid_pm25_dates": valid_targets,
        "dates_with_valid_target_and_history": eligible,
    }


def summary(values: list) -> dict:
    if not values:
        return {"n": 0}
    return {"n": len(values), "min": min(values), "median": median(values), "max": max(values)}


def station_history(days: list[date], observations: dict, examples: int) -> dict:
    by_year, by_season = defaultdict(list), defaultdict(list)
    runs, changes = [], []
    previous = None
    for day in days:
        season = ("DJF", "MAM", "JJA", "SON")[day.month % 12 // 3]
        year = str(day.year)
        obs = observations.get(day)
        count = obs.station_count if obs else None
        by_year[year].append(count)
        by_season[season].append(count)
        if count is not None:
            if count != previous:
                runs.append({"start": day, "end": day, "station_count": count})
            else:
                runs[-1]["end"] = day
            if previous is not None and previous != count:
                changes.append({"date": day, "change": count - previous})
        previous = count

    def grouped(groups: dict) -> dict:
        return {
            key: summary([value for value in values if value is not None])
            | {"unavailable_days": values.count(None)}
            for key, values in sorted(groups.items())
        }

    return {
        "by_year": grouped(by_year),
        "by_season": grouped(by_season),
        "number_of_constant_count_runs": len(runs),
        "longest_constant_count_runs": sorted(
            runs, key=lambda run: (run["start"] - run["end"], run["start"])
        )[:examples],
        "number_of_nonzero_consecutive_count_changes": len(changes),
        "largest_consecutive_changes": sorted(
            changes, key=lambda row: (-abs(row["change"]), row["date"])
        )[:examples],
    }


def concentration_history(observations: dict, development_end: date, examples: int) -> dict:
    development = {
        day: obs.pm25_ug_m3 for day, obs in sorted(observations.items())
        if day <= development_end and obs.pm25_ug_m3 is not None
    }
    values = list(development.values())
    changes = [
        {"date": day, "change_ug_m3": round(value - development[day - DAY], 2)}
        for day, value in development.items() if day - DAY in development
    ]
    # The upper Tukey fence screens unusual values without removing them.
    fence = None
    if len(values) >= 2:
        first, _, third = quantiles(values, n=4, method="inclusive")
        fence = round(third + 1.5 * (third - first), 4)
    return {
        "summary_ug_m3": summary(values),
        "upper_tukey_fence_ug_m3": fence,
        "days_above_fence": sum(value > fence for value in values) if fence is not None else 0,
        "highest_values": [
            {"date": day, "pm25_ug_m3": value}
            for day, value in sorted(development.items(), key=lambda item: (-item[1], item[0]))[:examples]
        ],
        "largest_absolute_consecutive_changes": sorted(
            changes, key=lambda row: (-abs(row["change_ug_m3"]), row["date"])
        )[:examples],
    }
