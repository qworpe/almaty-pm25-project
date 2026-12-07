"""Build shared examples from observed calendar history."""

from dataclasses import dataclass
from datetime import date
from typing import Iterator, Mapping

from src.data import DAY, Observation, calendar
from src.splits import DevelopmentFold, development_folds


@dataclass(frozen=True)
class ForecastExample:
    target_date: date
    history: tuple[float, ...]
    observed: float

    @property
    def origin(self) -> date:
        return self.target_date - DAY


def pm25_history(
    observations: Mapping[date, Observation], origin: date, history_days: int
) -> tuple[float, ...] | None:
    """Return the oldest-to-newest history or mark the calendar window incomplete."""
    if history_days < 1:
        raise ValueError("history_days must be positive")
    values = []
    for day in calendar(origin - (history_days - 1) * DAY, origin):
        row = observations.get(day)
        if row is None or row.pm25_ug_m3 is None:
            return None
        values.append(row.pm25_ug_m3)
    return tuple(values)


def build_examples(
    observations: Mapping[date, Observation], targets: list[date], history_days: int
) -> tuple[list[ForecastExample], dict[date, str]]:
    """Use common target and history eligibility independently of the baseline."""
    if targets != sorted(set(targets)):
        raise ValueError("target dates must be sorted and unique")
    rows = []
    excluded = {}
    for day in targets:
        target = observations.get(day)
        if target is None:
            excluded[day] = "absent_target_date"
        elif target.pm25_ug_m3 is None:
            excluded[day] = "invalid_or_missing_target"
        else:
            history = pm25_history(observations, day - DAY, history_days)
            if history is None:
                excluded[day] = "incomplete_pm25_history"
            else:
                rows.append(ForecastExample(day, history, target.pm25_ug_m3))
    return rows, excluded


@dataclass(frozen=True)
class FoldExamples:
    fold: DevelopmentFold
    training: list[ForecastExample]
    validation: list[ForecastExample]
    excluded_validation: dict[date, str]


def development_examples(
    development: Mapping[date, Observation], dates: dict
) -> Iterator[FoldExamples]:
    """Build eligible examples from the same date windows for all models."""
    if not development:
        raise ValueError("no observations in development")
    folds = development_folds(
        min(development), dates["development_end"], dates["holdout_start"],
        dates["first_validation_year"],
    )
    for fold in folds:
        training, _ = build_examples(development, fold.training_dates(), dates["history_days"])
        validation, excluded = build_examples(development, fold.validation_dates(), dates["history_days"])
        if not training or not validation:
            raise ValueError(f"fold {fold.year} has no eligible training or validation targets")
        yield FoldExamples(fold, training, validation, excluded)
