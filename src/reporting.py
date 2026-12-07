"""Build the local date viewer and the aggregate portfolio documents."""

import csv
import json
from datetime import date
from html import escape
from math import isfinite
from pathlib import Path
from string import Template

from src.data import DAY, Observation, calendar
from src.features import pm25_history
from src.report_pdf import render_pdf
from src.splits import season

TEMPLATES = Path("reports/templates")
LABELS = {
    "persistence": "Persistence",
    "seven_day_mean": "Seven-day mean",
    "weekly_seasonal_naive": "Weekly seasonal naive",
    "ridge_today": "Ridge (latest value)",
    "ridge_history": "Ridge (history)",
    "ridge_calendar": "Ridge (calendar)",
    "ridge_stations": "Ridge (stations)",
    "hist_gradient_boosting": "Histogram gradient boosting",
}


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def template(name: str, context: dict) -> str:
    return Template((TEMPLATES / name).read_text(encoding="utf-8")).substitute(context)


def demo_dates(config: dict, metrics: dict, predictions: list[dict], observations: dict[date, Observation]) -> dict:
    protocol, dates = config["final_evaluation"], config["dates"]
    primary, reference = protocol["primary_model"], protocol["reference_baseline"]
    coverage = metrics["coverage"]
    scoring_dates = [row["target_date"] for row in predictions]
    if scoring_dates != coverage["scoring_dates"] or len(set(scoring_dates)) != coverage["holdout_target_count"]:
        raise ValueError("prediction rows do not match common holdout scoring dates")
    excluded = coverage["excluded_dates"]
    by_target = dict(zip(scoring_dates, predictions, strict=True))
    targets = calendar(dates["holdout_start"], dates["holdout_end"])
    all_dates = {target.isoformat() for target in targets}
    if set(by_target) & excluded.keys() or set(by_target) | excluded.keys() != all_dates:
        raise ValueError("prediction and exclusion dates do not partition the frozen holdout")

    result = {}
    for target in targets:
        key = target.isoformat()
        if key in excluded:
            result[key] = {"reason": excluded[key]}
            continue
        row = by_target[key]
        origin = target - DAY
        history = pm25_history(observations, origin, dates["history_days"])
        observed = float(row["observed_ug_m3"])
        count = observations[origin].station_count
        row_count = int(row["origin_station_count"]) if row["origin_station_count"] else None
        forecasts = {name: float(row[model]) for name, model in (("primary", primary), ("reference", reference))}
        if (
            row["origin_date"] != origin.isoformat() or row["season"] != season(target) or history is None
            or observed != observations[target].pm25_ug_m3 or row_count != count
            or not all(isfinite(value) for value in forecasts.values())
        ):
            raise ValueError(f"invalid or mismatched prediction row on {target}")
        result[key] = {
            "origin": origin.isoformat(), "history": history, "observed": observed,
            "stationCount": count,
            "winterEvent": season(target) == "DJF" and observed > protocol["winter_quantile_ug_m3"],
            **forecasts,
        }
    return result


def render_demo(config: dict, metrics: dict, predictions: list[dict], observations: dict[date, Observation]) -> str:
    dates = demo_dates(config, metrics, predictions, observations)
    start, end = next(iter(dates)), next(reversed(dates))
    primary = LABELS[config["final_evaluation"]["primary_model"]]
    payload = json.dumps(
        {"dates": dates, "timezone": config["source"]["timezone"], "primaryLabel": primary},
        ensure_ascii=False, separators=(",", ":"), allow_nan=False,
    ).replace("<", "\\u003c")
    return template("demo.html", {
        "period": f"{start} to {end}",
        "start": start, "end": end, "initial": next((day for day in dates if "reason" not in dates[day]), start),
        "primary": escape(primary), "source_url": escape(config["source"]["license_url"], quote=True),
        "payload": payload,
    })


def fmt(value: str | float | None, digits: int = 2) -> str:
    if value == "" or value is None:
        return "Undefined"
    return f"{float(value):.{digits}f}"


def render_documents(config: dict, audit: dict, development: dict, holdout: dict, network: list[dict]) -> tuple[str, bytes]:
    dates, protocol, source = config["dates"], config["final_evaluation"], config["source"]
    primary, reference = protocol["primary_model"], protocol["reference_baseline"]
    start, end = dates["holdout_start"], dates["holdout_end"]
    years = f"{start.year}–{end.year}"
    rows = {
        (row["model"], row["season"], row["metric_group"], row["threshold"]): row
        for row in holdout["metrics"]
    }

    def regression(model: str, group: str) -> dict:
        return rows[model, group, "regression", ""]

    def event(model: str, group: str, name: str) -> dict:
        return rows[model, group, "event", name]

    def measures(row: dict) -> tuple[str, str]:
        return fmt(row["mae"]), fmt(row["rmse"])

    overall = regression(primary, "overall")
    baseline = regression(reference, "overall")
    winter = regression(primary, "DJF")
    primary_winter_event = event(primary, "DJF", "development_winter_quantile")
    support = primary_winter_event["event_support"]
    worst = {row["model"]: row for row in holdout["worst_winter_days"]["metrics"]}
    cases = holdout["winter_case_coverage"]
    overlap = [row for row in network if row["analysis"] == "origin_to_target_change"]
    stable = {
        (row["model"], row["group"]): row for row in network
        if row["analysis"] == "regime_scores" and row["regime"] == "stable_count"
    }
    stable_primary_winter = stable[primary, "DJF"]
    network_known = sum(int(row["known_count_days"]) for row in overlap)
    network_changes = sum(int(row["changed_days"]) for row in overlap)
    models = (*protocol["baselines"], *protocol["ridge_variants"], protocol["boosting_model"])
    dev = {
        row["model"]: row for row in development["pooled_development_comparison"]
        if row["season"] == "overall"
    }
    winter_threshold = fmt(protocol["winter_quantile_ug_m3"])
    station_years = audit["station_history_through_holdout_end"]["by_year"]
    case_interpretation = ""
    if support:
        winter_criteria = holdout["success_criteria"]["winter_high_event_mae"]
        winter_result = (
            f"The holdout had {support} winter days above {winter_threshold} µg/m³. "
            f"The primary model's high-event MAE difference versus persistence was "
            f"{winter_criteria['mae_delta_ug_m3']:+.2f} µg/m³."
        )
    else:
        winter_result = (
            f"No winter day exceeded the frozen {winter_threshold} µg/m³ high-event threshold, "
            "so winter high-event MAE is undefined."
        )
        if winter["n"]:
            start_year = str(dates["first_validation_year"])
            end_year = str(end.year)
            start_median = station_years[start_year]["median"]
            end_median = station_years[end_year]["median"]
            case_interpretation = (
                "The holdout winter maximum fell below the development upper-tail cutoff, "
                "consistent with a lower observed upper tail in the holdout. Across the study period, "
                f"the annual median reporting count fell from {start_median:g} in {start_year} "
                f"to {end_median:g} in {end_year}. Changing station coverage can affect the city aggregate. "
                "Attributing the shift to network changes would require station-level evidence. "
                f"The {worst[primary]['n']} highest observed winter days therefore provide the primary "
                "diagnostic of peak underprediction in this holdout."
            )
    archive_start = audit["date_bounds"]["archive_first"]
    context = {
        "holdout_years": years, "primary_label": LABELS[primary],
        "overall_gain": fmt(100 * (baseline["mae"] - overall["mae"]) / baseline["mae"], 1),
        "readme_scores": "\n".join(
            f"| {LABELS[m]} | {fmt(regression(m, 'overall')['mae'])} | {fmt(regression(m, 'DJF')['mae'])} |"
            for m in (primary, reference, protocol["boosting_model"])
        ),
        "holdout_n": f"{overall['n']:,}", "holdout_calendar_n": f"{len(calendar(start, end)):,}",
        "winter_n": winter["n"], "winter_result": winter_result, "worst_n": worst[primary]["n"],
        "primary_under": worst[primary]["underpredicted"], "reference_under": worst[reference]["underpredicted"],
        "archive_start": archive_start, "development_end": dates["development_end"],
        "development_gaps": len(audit["development"]["absent_dates"]),
        "history_days": dates["history_days"], "minimum_python": "3.11",
        "source_repository": source["license_url"].split("/blob/", 1)[0], "source_license": source["license_url"],
        "source_revision": source["revision"], "reference_mae": fmt(baseline["mae"]),
        "primary_mae": fmt(overall["mae"]), "timezone": source["timezone"],
        "project_rows": f"{audit['through_holdout_end']['present_dates']:,}",
        "first_validation": dates["first_validation_year"], "last_validation": dates["development_end"].year,
        "training_n": f"{holdout['coverage']['development_target_count']:,}",
        "who_threshold": fmt(protocol["who_guideline_ug_m3"], 0), "winter_threshold": winter_threshold,
        "winter_percentile": f"{protocol['winter_quantile_probability']:.0%}".replace("%", "th"),
        "development_n": f"{dev[primary]['n']:,}",
        "feature_maes": ", ".join(fmt(dev[model]["mae"]) for model in protocol["ridge_variants"]),
        "case_result": (
            f"The case rule selected {cases['selected']} of {cases['requested']} requested positive underpredictions."
            if support else "The frozen case rule yields no qualifying panels."
        ),
        "case_interpretation": case_interpretation,
        "network_known": network_known, "network_changes": network_changes,
        "stable_n": stable[primary, "overall"]["n"], "stable_winter_n": stable_primary_winter["n"],
        "stable_winter_primary": fmt(stable_primary_winter["mae"]),
        "stable_winter_reference": fmt(stable[reference, "DJF"]["mae"]),
    }

    def draw_figure(page, name):
        if name == "stations":
            page.station_chart(station_years)
        elif name == "timeline":
            page.timeline(f"{archive_start} to {dates['development_end']}", f"{start} to {end}")
        elif name == "results":
            page.table(
                ("Model", "Overall MAE", "RMSE", "DJF MAE", "RMSE"),
                [(LABELS[m], *measures(regression(m, "overall")), *measures(regression(m, "DJF"))) for m in models],
                (170, 91, 70, 86, 70),
            )
        elif name == "seasons":
            page.table(
                ("Season", "Dates", "Ridge MAE / RMSE", "Persistence MAE / RMSE"),
                [(group, regression(primary, group)["n"], " / ".join(measures(regression(primary, group))),
                  " / ".join(measures(regression(reference, group)))) for group in ("DJF", "MAM", "JJA", "SON")],
                (78, 65, 155, 189),
            )
        elif name == "events":
            page.table(
                ("Model / scope", "Events", "TP / FP / FN / TN", "Precision", "Recall", "F1"),
                [(f"{LABELS[model]} / {group}", row["event_support"],
                  " / ".join(str(row[key]) for key in ("tp", "fp", "fn", "tn")),
                  *(fmt(row[key]) for key in ("precision", "recall", "f1")))
                 for model in (primary, reference) for group in ("overall", "DJF")
                 for row in (event(model, group, "who_guideline"),)],
                (152, 45, 107, 64, 60, 59),
            )
        elif name == "worst":
            page.table(
                ("Model", "Dates", "Underpredicted", "Mean signed error (µg/m³)"),
                [(LABELS[model], worst[model]["n"], worst[model]["underpredicted"],
                  fmt(worst[model]["mean_signed_error_ug_m3"]))
                 for model in (primary, reference, protocol["boosting_model"])],
                (149, 49, 104, 185),
            )
        else:
            raise ValueError(f"unknown report figure: {name}")

    return template("readme.md", context), render_pdf(template("report.txt", context), draw_figure)


def build_publication(config: dict, observations: dict[date, Observation]) -> dict[Path, bytes]:
    output = Path(config["final_evaluation"]["output_dir"])
    audit = read_json(Path("reports/audit.json"))
    development = read_json(Path("reports/development/model_selection.json"))
    holdout = read_json(output / "metrics.json")
    source = config["source"]
    if (
        holdout["config"] != json.loads(json.dumps(config, default=str))
        or audit["source"]["revision"] != source["revision"] or audit["source"]["sha256"] != source["sha256"]
        or development["source_revision"] != source["revision"] or development["source_sha256"] != source["sha256"]
    ):
        raise ValueError("report inputs do not match the frozen configuration and source")
    demo = render_demo(config, holdout, read_csv(output / "predictions.csv"), observations)
    readme, report = render_documents(config, audit, development, holdout, read_csv(output / "network_sensitivity.csv"))
    return {
        Path("reports/demo/index.html"): demo.encode("utf-8"),
        Path("reports/report.pdf"): report,
        Path("README.md"): readme.encode("utf-8"),
    }
