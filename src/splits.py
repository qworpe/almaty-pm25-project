"""Calendar boundaries for expanding-window validation."""

from dataclasses import dataclass
from datetime import date

from src.data import DAY, calendar


@dataclass(frozen=True)
class DevelopmentFold:
    year: int
    train_start: date
    train_end: date
    validation_start: date
    validation_end: date

    def training_dates(self) -> list[date]:
        return calendar(self.train_start, self.train_end)

    def validation_dates(self) -> list[date]:
        return calendar(self.validation_start, self.validation_end)


def development_folds(
    first_observation: date, development_end: date, holdout_start: date, first_year: int
) -> list[DevelopmentFold]:
    """Define training and validation by target date before building history."""
    if development_end + DAY != holdout_start:
        raise ValueError("development must end the day before holdout starts")
    if not first_observation.year < first_year <= development_end.year:
        raise ValueError("the first validation year must allow earlier training and fall in development")
    folds = []
    for year in range(first_year, development_end.year + 1):
        validation_start = date(year, 1, 1)
        folds.append(DevelopmentFold(
            year=year,
            train_start=first_observation,
            train_end=validation_start - DAY,
            validation_start=validation_start,
            validation_end=min(date(year, 12, 31), development_end),
        ))
    return folds


def season(day: date) -> str:
    return ("DJF", "MAM", "JJA", "SON")[day.month % 12 // 3]
