"""Command-line entry point for the Almaty forecasting project."""

import argparse
import csv
import hashlib
import json
import sys
import tomllib
from io import StringIO
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import URLError
from urllib.request import urlopen

from src.baselines import evaluate_baselines
from src.data import calendar, concentration_history, continuity, read_archive, station_history

ISSUANCE = (
    "The publisher describes daily updates and retrospective corrections. The daily CSV "
    "contains calendar dates only. Publication latency and the values or station counts "
    "available at individual historical origins cannot be established from this snapshot."
)


def write_atomically(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def checked_archive(source: dict) -> Path:
    path = Path(source["cache_path"])
    from_cache = path.exists()
    if from_cache:
        archive = path.read_bytes()
    else:
        with urlopen(source["pinned_url"], timeout=30) as response:
            archive = response.read()
    if hashlib.sha256(archive).hexdigest() != source["sha256"]:
        raise ValueError(f"archive SHA-256 mismatch for {path}")
    if not from_cache:
        write_atomically(path, archive)
    return path


def run_audit(config: dict) -> dict:
    source = config["source"]
    dates = config["dates"]
    observations, quality = read_archive(checked_archive(source))
    first, last = min(observations), max(observations)
    development_end = dates["development_end"]
    holdout_start, holdout_end = dates["holdout_start"], dates["holdout_end"]
    if holdout_start != development_end + timedelta(days=1) or holdout_start > holdout_end:
        raise ValueError("invalid development and holdout date boundaries")
    history_days = dates["history_days"]
    if history_days < 1:
        raise ValueError("history_days must be positive")
    examples = config["audit"]["extreme_examples"]
    project_days = calendar(first, holdout_end)
    full = continuity(calendar(first, last), observations, history_days)
    project = continuity(project_days, observations, history_days)
    holdout = continuity(calendar(holdout_start, holdout_end), observations, history_days)
    claims = config["claims"]
    development_days = calendar(first, development_end)
    return {
        "source": source,
        "quality": quality,
        "release_timing": ISSUANCE,
        "date_bounds": {"archive_first": first, "archive_last": last, **dates},
        "full_archive": full,
        "through_holdout_end": project,
        "development": continuity(development_days, observations, history_days),
        "holdout": holdout,
        "claims": {
            "project_count": [claims["rows_through_holdout"], project["present_dates"]],
            "first_month": [claims["first_month"], first.strftime("%Y-%m")],
            "archive_last_month": [claims["last_month"], last.strftime("%Y-%m")],
            "holdout_distinct_dates": [claims["holdout_dates"], holdout["present_dates"]],
        },
        "station_history_through_holdout_end": station_history(project_days, observations, examples),
        "development_concentration": concentration_history(observations, development_end, examples),
    }


def render_audit(audit: dict) -> str:
    source = audit["source"]
    quality = audit["quality"]
    bounds = audit["date_bounds"]
    full = audit["full_archive"]
    holdout = audit["holdout"]
    development = audit["development"]
    project = audit["through_holdout_end"]
    stations = audit["station_history_through_holdout_end"]
    concentration = audit["development_concentration"]
    lines = [
        "# Almaty daily PM2.5 data audit",
        "",
        f"Source revision [`{source['revision']}`]({source['pinned_url']}).",
        f"Archive SHA-256 `{source['sha256']}`.",
        f"First project retrieval {source['first_retrieved_utc']}.",
        f"Publisher units {source['units']} and calendar timezone `{source['timezone']}`.",
        f"[Publisher license and upstream terms notice]({source['license_url']}).",
        "",
        "## Claims and coverage",
        "",
        "| Claim | Expected | Observed |",
        "|---|---:|---:|",
    ]
    for name, (expected, observed) in audit["claims"].items():
        lines.append(f"| {name.replace('_', ' ').capitalize()} | {expected} | {observed} |")
    lines.extend([
        "",
        f"The pinned archive contains {quality['raw_rows']:,} rows on {full['present_dates']:,} "
        f"distinct dates from {bounds['archive_first']} through {bounds['archive_last']}. "
        f"It includes {full['present_dates'] - project['present_dates']:,} dates after the holdout.",
        f"There are {len(full['absent_dates'])} absent calendar dates in the full archive "
        f"and {len(project['absent_dates'])} through the holdout end.",
        f"Missing dates through the holdout end: {', '.join(project['absent_dates']) or 'none'}.",
        f"Development has {development['dates_with_valid_target_and_history']:,} and holdout has "
        f"{holdout['dates_with_valid_target_and_history']:,} / {holdout['calendar_days']:,} dates "
        f"with valid targets and all {bounds['history_days']} preceding calendar days observed.",
        "",
        "## Schema and values",
        "",
        f"CSV header `{', '.join(quality['header'])}`.",
        "Canonical PM2.5 maps from `value_ugm3` and station count from `n_stations`.",
        f"Identical duplicate rows counted: {quality['identical_duplicate_rows']}.",
        f"Dates with valid PM2.5 and zero reporting stations: "
        f"{quality['valid_pm25_with_zero_stations_dates']}.",
        f"Dates with valid PM2.5 and unavailable station count: "
        f"{quality['valid_pm25_with_missing_or_invalid_station_count_dates']}.",
        "",
        "| Field | Missing cells | Invalid numeric cells |",
        "|---|---:|---:|",
    ])
    for field in quality["header"]:
        invalid = quality["invalid_numeric_fields"].get(field, "—")
        lines.append(f"| `{field}` | {quality['missing_fields'][field]} | {invalid} |")
    lines.extend([
        "",
        "## Station count through the holdout end",
        "",
        "| Group | Days with count | Unavailable days | Min | Median | Max |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for group in ("by_year", "by_season"):
        for name, stats in stations[group].items():
            lines.append(
                f"| {name} | {stats['n']} | {stats['unavailable_days']} | "
                f"{stats.get('min', '—')} | {stats.get('median', '—')} | {stats.get('max', '—')} |"
            )
    lines.extend([
        "",
        f"{stations['number_of_constant_count_runs']:,} contiguous constant-count runs and "
        f"{stations['number_of_nonzero_consecutive_count_changes']:,} nonzero consecutive-day "
        "count changes. See the JSON for the longest runs and largest count changes.",
        "",
        "## Development concentrations",
        "",
    ])
    stats = concentration["summary_ug_m3"]
    if stats["n"]:
        lines.append(
            f"Minimum, median and maximum are {stats['min']}, {stats['median']} and "
            f"{stats['max']} {source['units']}. "
            f"{concentration['days_above_fence']:,} days exceed the screening fence of "
            f"{concentration['upper_tukey_fence_ug_m3']} {source['units']}. "
            "Valid extremes were retained. See the JSON for dates and changes."
        )
    lines.extend(["", "## Issuance availability", "", audit["release_timing"], ""])
    return "\n".join(lines)


def write_development_baselines(config: dict) -> tuple[Path, Path]:
    source = config["source"]
    observations, _ = read_archive(checked_archive(source))
    metrics, coverage = evaluate_baselines(observations, config["dates"], config["evaluation"])
    coverage["source_revision"] = source["revision"]
    coverage["source_sha256"] = source["sha256"]
    coverage["forecast_issue_timezone"] = source["timezone"]
    return write_development_results(config, "baselines", "baseline_coverage", metrics, coverage)


def write_development_ridge(config: dict) -> tuple[Path, Path]:
    from src.models import evaluate_ridge

    observations, _ = read_archive(checked_archive(config["source"]))
    metrics, selection = evaluate_ridge(
        observations, config["dates"], config["evaluation"], config["ridge"]["alphas"], config["seed"],
    )
    selection["source_revision"] = config["source"]["revision"]
    selection["source_sha256"] = config["source"]["sha256"]
    return write_development_results(config, "ridge", "ridge_selection", metrics, selection, ("alpha",))


def write_development_boosting(config: dict, config_path: Path) -> None:
    from time import perf_counter

    from src.selection import frozen_toml, select_models

    start = perf_counter()
    observations, _ = read_archive(checked_archive(config["source"]))
    metrics, selection, frozen = select_models(observations, config)
    write_development_results(config, "boosting", "model_selection", metrics, selection)
    frozen_path = config_path.with_name("frozen.toml")
    write_atomically(frozen_path, frozen_toml(frozen).encode("utf-8"))
    print(f"Final protocol written to {frozen_path}. Development run: {perf_counter() - start:.2f} s.")


def write_development_results(
    config: dict, metrics_name: str, metadata_name: str, metrics: list[dict], metadata: dict,
    extra_columns: tuple[str, ...] = (),
) -> tuple[Path, Path]:
    columns = (
        "fold", "model", "season", "metric_group", "threshold", "n", "mae", "rmse",
        "event_support", "tp", "fp", "fn", "tn", "precision", "recall", "f1",
    ) + extra_columns
    metrics_csv = render_csv(metrics, columns)
    output = Path(config["evaluation"]["output_dir"])
    metrics_path = output / f"{metrics_name}.csv"
    metadata_path = output / f"{metadata_name}.json"
    write_atomically(metrics_path, metrics_csv.encode("utf-8"))
    write_atomically(
        metadata_path,
        (json.dumps(metadata, indent=2, default=str) + "\n").encode("utf-8"),
    )
    print(f"Development results written to {metrics_path} and {metadata_path}.")
    return metrics_path, metadata_path


def write_holdout(config: dict) -> tuple[Path, ...]:
    from src.analysis import holdout_metrics, network_sensitivity, prediction_rows, score_holdout
    from src.cases import render_cases

    observations, _ = read_archive(checked_archive(config["source"]))
    days, coverage = score_holdout(observations, config)
    output = Path(config["final_evaluation"]["output_dir"])
    metrics = holdout_metrics(days, coverage, config)
    table, panels = render_cases(days, observations, config)
    artifacts = {
        "predictions.csv": render_csv(prediction_rows(days, observations)),
        "metrics.json": json.dumps(metrics, indent=2, default=str, allow_nan=False) + "\n",
        "network_sensitivity.csv": render_csv(network_sensitivity(days, observations)),
        "cases/case_table.md": table,
        "cases/panels.html": panels,
    }
    for filename, content in artifacts.items():
        write_atomically(output / filename, content.encode("utf-8"))
    print(f"Holdout results for {len(days)} dates written to {output}.")
    return tuple(output / filename for filename in artifacts)


def render_csv(rows: list[dict], columns: tuple[str, ...] | None = None) -> str:
    if columns is None:
        columns = tuple(dict.fromkeys(key for row in rows for key in row))
    with StringIO(newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return stream.getvalue()


def write_report(config: dict) -> tuple[Path, ...]:
    from src.reporting import build_publication

    holdout = Path(config["final_evaluation"]["output_dir"])
    if not (holdout / "predictions.csv").is_file():
        write_holdout(config)
    observations, _ = read_archive(checked_archive(config["source"]))
    artifacts = build_publication(config, observations)
    for path, content in artifacts.items():
        write_atomically(path, content)
        print(f"Wrote {path}.")
    return tuple(artifacts)


def write_audit(config: dict) -> tuple[Path, Path]:
    audit = run_audit(config)
    output = Path(config["audit"]["output_dir"])
    metrics_path, narrative_path = output / "audit.json", output / "audit.md"
    write_atomically(metrics_path, (json.dumps(audit, indent=2, default=str) + "\n").encode())
    write_atomically(narrative_path, render_audit(audit).encode())
    print(f"Audit written to {metrics_path} and {narrative_path}.")
    return metrics_path, narrative_path


def reproduce(config: dict, config_path: Path) -> None:
    from time import perf_counter

    from threadpoolctl import threadpool_limits

    from src.reproduction import MANIFEST_PATH, check_frozen, checkout_state, run_manifest
    from src.selection import select_models

    start = perf_counter()
    state = checkout_state()
    frozen_path = config_path.with_name("frozen.toml")
    source = config["source"]
    observations, _ = read_archive(checked_archive(source))
    with threadpool_limits(limits=config["boosting"]["threads"]):
        boost_metrics, selection, reconstructed = select_models(observations, config)
        frozen = check_frozen(frozen_path, reconstructed)
        verified_at = perf_counter()
        summary_files = (
            *write_audit(config),
            *write_development_baselines(config),
            *write_development_ridge(config),
            *write_development_results(config, "boosting", "model_selection", boost_metrics, selection),
        )
        development_at = perf_counter()
        holdout_files = write_holdout(frozen)
        holdout_at = perf_counter()
        publication_files = write_report(frozen)
        completed_at = perf_counter()

        local_outputs = {
            Path("reports/demo/index.html"),
            Path(config["audit"]["output_dir"]) / "audit.json",
            Path(config["audit"]["output_dir"]) / "audit.md",
            Path(frozen["final_evaluation"]["output_dir"]) / "predictions.csv",
            *(path for path in holdout_files if path.parent.name == "cases"),
        }
        artifacts = {
            path: "local" if path in local_outputs else "tracked"
            for path in (*summary_files, *holdout_files, *publication_files)
        }
        manifest = run_manifest(
            config_path, frozen_path, source, selection, artifacts, state,
            {
                "verify_development_selection": verified_at - start,
                "write_audit_and_development": development_at - verified_at,
                "score_holdout": holdout_at - development_at,
                "build_publication": completed_at - holdout_at,
                "total_before_manifest": completed_at - start,
            },
        )
    write_atomically(MANIFEST_PATH, (json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    print(f"Reproduction manifest written to {MANIFEST_PATH}.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    audit_parser = subcommands.add_parser("audit", help="audit the pinned daily export")
    audit_parser.add_argument("--config", required=True, type=Path)
    evaluate_parser = subcommands.add_parser("evaluate", help="score development or frozen holdout forecasts")
    evaluate_parser.add_argument("--config", required=True, type=Path)
    evaluate_parser.add_argument("--split", required=True, choices=("development", "holdout"))
    evaluate_parser.add_argument("--stage", choices=("baselines", "ridge", "boosting"))
    report_parser = subcommands.add_parser("report", help="build the aggregate report and local date viewer")
    report_parser.add_argument("--config", required=True, type=Path)
    reproduce_parser = subcommands.add_parser("reproduce", help="verify and regenerate the frozen portfolio")
    reproduce_parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    try:
        with args.config.open("rb") as stream:
            config = tomllib.load(stream)
        if args.command == "evaluate":
            if args.split == "holdout":
                if args.stage is not None:
                    parser.error("--stage applies only to the development split")
                write_holdout(config)
            elif args.stage == "boosting":
                write_development_boosting(config, args.config)
            elif args.stage == "ridge":
                write_development_ridge(config)
            else:
                write_development_baselines(config)
            return 0
        if args.command == "report":
            write_report(config)
            return 0
        if args.command == "reproduce":
            reproduce(config, args.config)
            return 0
        write_audit(config)
    except (OSError, URLError, ValueError, KeyError, EOFError, ImportError) as error:
        print(f"{args.command.capitalize()} failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
