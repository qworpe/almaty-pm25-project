"""Evaluate and diagnose the frozen holdout forecasts."""

from datetime import date
from statistics import mean

import sklearn
from threadpoolctl import threadpool_limits

from src.baselines import BASELINES, ScoredDay, baseline_forecasts, summarize
from src.boosting import BOOSTING, boosting_model
from src.data import DAY, Observation, calendar, summary
from src.features import build_examples
from src.metrics import Prediction, ThresholdPrediction, event_metrics, regression_metrics
from src.models import VARIANTS, check_station_training, ridge_features, ridge_pipeline
from src.splits import season

WINTER_THRESHOLD = "development_winter_quantile"


def validate_protocol(config: dict) -> tuple[str, ...]:
    protocol = config["final_evaluation"]
    required = {
        "event_comparison": "strictly_greater_than",
        "history_support": "complete_calendar_history_and_valid_target",
        "refit_policy": "once_on_all_eligible_development_targets",
        "holdout_history_policy": "observations_through_each_forecast_origin",
        "primary_success_metric": "holdout_overall_mae_vs_reference",
        "winter_success_metric": "holdout_djf_quantile_event_mae_vs_reference",
        "worst_winter_sort": "observed_descending_then_earlier_date",
        "winter_case_sort": "positive_underprediction_descending_then_earlier_date",
        "winter_case_event": "djf_strictly_above_frozen_quantile",
        "stable_station_window": "constant_known_count_across_history_and_target",
        "ridge_solver": "svd",
        "weather_enabled": False,
    }
    for key, expected in required.items():
        if protocol[key] != expected:
            raise ValueError(f"unsupported holdout protocol setting: {key}")
    baselines = tuple(protocol["baselines"])
    variants = tuple(protocol["ridge_variants"])
    boost = protocol["boosting_model"]
    learned = variants + (boost,)
    if (
        baselines != BASELINES or variants != VARIANTS or boost != BOOSTING
        or protocol["primary_model"] not in learned
        or protocol["reference_baseline"] not in baselines
        or set(config["ridge_alphas"]) != set(variants)
    ):
        raise ValueError("invalid frozen candidate list")
    settings = config["boosting"]
    if settings["loss"] != "squared_error" or settings["early_stopping"] is not False:
        raise ValueError("unsupported frozen boosting loss or early stopping")
    return baselines + learned


def score_holdout(
    observations: dict[date, Observation], config: dict,
) -> tuple[list[ScoredDay], dict]:
    """Fit each learned model once on development and score common target dates."""
    validate_protocol(config)
    dates = config["dates"]
    end, start, stop = (dates[key] for key in ("development_end", "holdout_start", "holdout_end"))
    history_days = dates["history_days"]
    if end + DAY != start or start > stop or history_days != 7:
        raise ValueError("invalid frozen holdout boundaries or history length")
    development = {day: row for day, row in observations.items() if day <= end}
    if not development:
        raise ValueError("no observations in development")
    training, _ = build_examples(development, calendar(min(development), end), history_days)
    validation, excluded = build_examples(observations, calendar(start, stop), history_days)
    if not training or not validation:
        raise ValueError("no eligible development or holdout targets")

    protocol = config["final_evaluation"]
    training_targets = [row.observed for row in training]
    forecasts = [baseline_forecasts(row.history) for row in validation]
    boost = config["boosting"]
    with threadpool_limits(limits=boost["threads"]):
        for variant in protocol["ridge_variants"]:
            model = ridge_pipeline(variant, config["ridge_alphas"][variant], config["seed"])
            train_x = [ridge_features(row, development, variant) for row in training]
            if variant == "ridge_stations":
                check_station_training(train_x)
            model.fit(train_x, training_targets)
            test_x = [ridge_features(row, observations, variant) for row in validation]
            for forecast, value in zip(forecasts, model.predict(test_x), strict=True):
                forecast[variant] = float(value)

        variant = boost["feature_variant"]
        model = boosting_model(boost, config["seed"])
        model.fit([ridge_features(row, development, variant) for row in training], training_targets)
        test_x = [ridge_features(row, observations, variant) for row in validation]
        for forecast, value in zip(forecasts, model.predict(test_x), strict=True):
            forecast[protocol["boosting_model"]] = float(value)

    scores = [
        ScoredDay(row, forecast, protocol["winter_quantile_ug_m3"])
        for row, forecast in zip(validation, forecasts, strict=True)
    ]
    return scores, {
        "development_target_count": len(training),
        "first_training_target": training[0].target_date,
        "last_training_target": training[-1].target_date,
        "holdout_target_count": len(validation),
        "scoring_dates": [row.target_date for row in validation],
        "excluded_dates": {day.isoformat(): reason for day, reason in excluded.items()},
    }


def signed_error(day: ScoredDay, model: str) -> float:
    return day.forecasts[model] - day.example.observed


def winter_event(day: ScoredDay) -> bool:
    return season(day.example.target_date) == "DJF" and day.example.observed > day.winter_cutoff


def winter_cases(days: list[ScoredDay], primary: str, limit: int) -> list[ScoredDay]:
    candidates = [day for day in days if winter_event(day) and signed_error(day, primary) < 0]
    return sorted(candidates, key=lambda day: (signed_error(day, primary), day.example.target_date))[:limit]


def winter_periods(days: list[ScoredDay], dates: dict, models: tuple[str, ...], who: float) -> list[dict]:
    grouped = {}
    for target in calendar(dates["holdout_start"], dates["holdout_end"]):
        if season(target) == "DJF":
            winter = target.year + (target.month == 12)
            grouped.setdefault(winter, set()).add(target.month)
    periods = []
    for winter, months in grouped.items():
        selected = [
            day for day in days if season(day.example.target_date) == "DJF"
            and day.example.target_date.year + (day.example.target_date.month == 12) == winter
        ]
        periods.append({
            "winter": f"{winter - 1}/{winter}",
            "months_in_holdout": sorted(months),
            "partial": len(months) < 3,
            "metrics": [row for row in summarize(selected, "holdout", who, models) if row["season"] == "DJF"],
        })
    return periods


def paired_differences(scores: list[dict], baselines: list[str]) -> list[dict]:
    comparable = {
        (row["season"], row["metric_group"], row["threshold"], row["model"]): row
        for row in scores if row["metric_group"] != "event"
    }
    differences = []
    for (group, metric, threshold, model), row in comparable.items():
        if model in baselines:
            continue
        for baseline in baselines:
            reference = comparable[group, metric, threshold, baseline]
            differences.append({
                "model": model, "baseline": baseline, "season": group,
                "metric_group": metric, "threshold": threshold, "n": row["n"],
                "mae_delta_ug_m3": row["mae"] - reference["mae"] if row["n"] else None,
                "rmse_delta_ug_m3": row["rmse"] - reference["rmse"] if row["n"] else None,
            })
    return differences


def holdout_metrics(days: list[ScoredDay], coverage: dict, config: dict) -> dict:
    protocol = config["final_evaluation"]
    primary, reference = protocol["primary_model"], protocol["reference_baseline"]
    models = tuple(days[0].forecasts)
    who = protocol["who_guideline_ug_m3"]
    scores = summarize(days, "holdout", who, models)
    paired = paired_differences(scores, protocol["baselines"])
    criteria = {}
    for name, group, metric, threshold in (
        ("overall_mae", "overall", "regression", ""),
        ("winter_high_event_mae", "DJF", "event_conditioned_regression", WINTER_THRESHOLD),
    ):
        row = next(
            row for row in paired if row["model"] == primary and row["baseline"] == reference
            and (row["season"], row["metric_group"], row["threshold"]) == (group, metric, threshold)
        )
        delta = row["mae_delta_ug_m3"]
        criteria[name] = row | {"improved": delta < 0 if delta is not None else None}

    winter = [day for day in days if season(day.example.target_date) == "DJF"]
    worst = sorted(winter, key=lambda day: (-day.example.observed, day.example.target_date))[
        :protocol["worst_winter_days"]
    ]
    worst_scores = []
    for model in models:
        errors = [signed_error(day, model) for day in worst]
        count = sum(error < 0 for error in errors)
        worst_scores.append({
            "model": model, "n": len(worst), "underpredicted": count,
            "underprediction_share": count / len(worst) if worst else None,
            "mean_signed_error_ug_m3": mean(errors) if worst else None,
        })

    return {
        "scikit_learn_version": sklearn.__version__,
        "config": config,
        "coverage": coverage,
        "metrics": scores,
        "paired_differences": paired,
        "success_criteria": criteria,
        "winter_periods": winter_periods(days, config["dates"], models, who),
        "worst_winter_days": {"dates": [day.example.target_date for day in worst], "metrics": worst_scores},
        "winter_case_coverage": {
            "requested": protocol["winter_cases"],
            "qualifying": sum(winter_event(day) and signed_error(day, primary) < 0 for day in days),
            "selected": len(winter_cases(days, primary, protocol["winter_cases"])),
        },
    }


def station_counts(day: ScoredDay, observations: dict[date, Observation]) -> tuple[int | None, ...]:
    target = day.example.target_date
    return tuple(observations[d].station_count for d in calendar(target - len(day.example.history) * DAY, target))


def station_regime(counts: tuple[int | None, ...]) -> str:
    if None in counts:
        return "unknown_count_in_window"
    return "stable_count" if len(set(counts)) == 1 else "variable_count"


def prediction_rows(days: list[ScoredDay], observations: dict[date, Observation]) -> list[dict]:
    rows = []
    for day in days:
        example = day.example
        counts = station_counts(day, observations)
        rows.append({
            "target_date": example.target_date, "origin_date": example.origin,
            "season": season(example.target_date), "observed_ug_m3": example.observed,
            "origin_station_count": counts[-2], "target_station_count": counts[-1],
            "station_window_regime": station_regime(counts),
        } | day.forecasts)
    return rows


def network_sensitivity(days: list[ScoredDay], observations: dict[date, Observation]) -> list[dict]:
    rows = []
    counts = {day.example.target_date: station_counts(day, observations) for day in days}
    winter = [day for day in days if season(day.example.target_date) == "DJF"]
    for group, selected in (
        ("winter_high_events", [day for day in winter if winter_event(day)]),
        ("other_winter_days", [day for day in winter if not winter_event(day)]),
    ):
        endpoints = [counts[day.example.target_date][-2:] for day in selected]
        known = [(origin, target) for origin, target in endpoints if None not in (origin, target)]
        changes = sum(origin != target for origin, target in known)
        rows.append({
            "analysis": "origin_to_target_change", "group": group,
            "n": len(selected), "known_count_days": len(known), "missing_count_days": len(selected) - len(known),
            "changed_days": changes, "changed_share": changes / len(known) if known else None,
        })
    for group in sorted({str(day.example.target_date.year) for day in days}) + ["DJF", "MAM", "JJA", "SON"]:
        selected = [day for day in days if group in (str(day.example.target_date.year), season(day.example.target_date))]
        stations = [counts[day.example.target_date][-1] for day in selected]
        known = [count for count in stations if count is not None]
        station_stats = summary(known)
        concentration = summary([day.example.observed for day in selected])
        rows.append({
            "analysis": "target_distribution", "group": group, "n": len(selected),
            "known_count_days": len(known), "missing_count_days": len(selected) - len(known),
            **{f"station_count_{key}": station_stats.get(key) for key in ("min", "median", "max")},
            **{f"observed_{key}_ug_m3": concentration.get(key) for key in ("min", "median", "max")},
        })

    regimes = {target: station_regime(values) for target, values in counts.items()}
    for regime in ("all", "stable_count", "variable_count", "unknown_count_in_window"):
        subset = [day for day in days if regime == "all" or regimes[day.example.target_date] == regime]
        for group, selected in (
            ("overall", subset),
            ("DJF", [day for day in subset if season(day.example.target_date) == "DJF"]),
            ("winter_high_events", [day for day in subset if winter_event(day)]),
        ):
            support = sum(winter_event(day) for day in selected)
            observed = summary([day.example.observed for day in selected])
            for model in days[0].forecasts:
                pairs = [Prediction(day.example.observed, day.forecasts[model]) for day in selected]
                errors = summary([pair.forecast - pair.observed for pair in pairs])
                detection = {}
                if group == "DJF":
                    labeled = [
                        ThresholdPrediction(pair, day.winter_cutoff)
                        for pair, day in zip(pairs, selected, strict=True)
                    ]
                    event_scores = event_metrics(labeled)
                    detection = {
                        key: event_scores[key] for key in ("tp", "fp", "fn", "tn", "precision", "recall", "f1")
                    }
                rows.append({
                    "analysis": "regime_scores", "group": group, "regime": regime, "model": model,
                    "winter_event_support": support,
                    **regression_metrics(pairs), **detection,
                    **{f"observed_{key}_ug_m3": observed.get(key) for key in ("min", "median", "max")},
                    **{f"signed_error_{key}_ug_m3": errors.get(key) for key in ("min", "median", "max")},
                })
    return rows
