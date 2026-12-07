"""Render the ranked holdout winter cases as a table and self-contained panels."""

from html import escape
from math import ceil

from src.analysis import signed_error, station_counts, winter_cases, winter_event
from src.baselines import ScoredDay
from src.data import DAY, calendar


def case_panel(day: ScoredDay, counts: tuple[int | None, ...], primary: str, reference: str) -> str:
    example = day.example
    target = example.target_date
    series = (*example.history, example.observed, day.forecasts[primary], day.forecasts[reference])
    lower = min(0, *series)
    upper = ceil(max(*series, day.winter_cutoff) / 50) * 50
    left, right, top, bottom = 72, 610, 38, 248
    spacing = (right - left) / len(example.history)

    def y(value: float) -> float:
        return bottom - (value - lower) / (upper - lower) * (bottom - top)

    positions = [left + spacing * index for index in range(len(example.history) + 1)]
    history = " ".join(
        f"{x:.2f},{y(value):.2f}" for x, value in zip(positions[:-1], example.history, strict=True)
    )
    svg = [
        f'<svg viewBox="0 0 805 328" role="img" aria-label="PM2.5 history and forecast for {target}">',
        '<rect width="805" height="328" fill="white"/>',
        '<g font-family="sans-serif" font-size="13" fill="#172438">',
        '<text x="12" y="22">µg/m³</text>',
    ]
    for tick in range(0, upper + 1, 50):
        level = y(tick)
        svg.append(f'<path d="M {left} {level:.2f} H {right}" stroke="#dde3ec"/>')
        svg.append(f'<text x="60" y="{level + 4:.2f}" text-anchor="end">{tick}</text>')
    cutoff = y(day.winter_cutoff)
    svg.append(f'<path d="M {left} {cutoff:.2f} H {right}" stroke="#5b6779" stroke-dasharray="6 5"/>')
    svg.append(f'<text x="79" y="{cutoff - 6:.2f}">Winter threshold {day.winter_cutoff:.2f}</text>')
    divider = right - spacing / 2
    svg.append(f'<path d="M {divider:.2f} {top} V {bottom}" stroke="#a0aaba" stroke-dasharray="3 4"/>')
    svg.append(f'<polyline points="{history}" fill="none" stroke="#1d4e89" stroke-width="2"/>')
    for x, value in zip(positions[:-1], example.history, strict=True):
        svg.append(f'<circle cx="{x:.2f}" cy="{y(value):.2f}" r="3.5" fill="#1d4e89"/>')
    markers = sorted([
        (example.observed, "Observed", "#1d4e89"),
        (day.forecasts[primary], "Ridge forecast" if primary.startswith("ridge") else "Model forecast", "#a63325"),
        (day.forecasts[reference], reference.replace("_", " ").capitalize(), "#187152"),
    ], reverse=True)
    last_label = top - 16
    for value, label, color in markers:
        level = y(value)
        label_y = max(last_label + 19, level)
        last_label = label_y
        svg.append(f'<circle cx="{right}" cy="{level:.2f}" r="4.5" fill="{color}"/>')
        svg.append(f'<path d="M {right + 5} {level:.2f} L 634 {label_y:.2f}" stroke="{color}"/>')
        svg.append(f'<text x="641" y="{label_y + 4:.2f}" fill="{color}">{label} {value:.2f}</text>')
    dates = calendar(target - len(example.history) * DAY, target)
    svg.append('<text x="20" y="300">Stations</text>')
    for x, shown_date, count in zip(positions, dates, counts, strict=True):
        svg.append(f'<text x="{x:.2f}" y="274" text-anchor="middle">{shown_date:%m-%d}</text>')
        label = str(count) if count is not None else "unknown"
        svg.append(f'<text x="{x:.2f}" y="300" text-anchor="middle">{label}</text>')
    svg.append('<text x="641" y="299">Target count is</text><text x="641" y="315">retrospective</text>')
    svg.append("</g></svg>")
    return "\n".join(svg)


def render_cases(days: list[ScoredDay], observations: dict, config: dict) -> tuple[str, str]:
    protocol = config["final_evaluation"]
    primary, reference = protocol["primary_model"], protocol["reference_baseline"]
    limit = protocol["winter_cases"]
    cases = winter_cases(days, primary, limit)
    source = config["source"]["license_url"]
    table = [
        "# Winter underprediction cases",
        "",
        f"{len(cases)} of {limit} requested cases available for `{primary}`.",
        "Ranking uses positive observed-minus-forecast error on DJF targets strictly above the frozen threshold.",
    ]
    panels = [
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Winter underprediction cases</title>',
        '<style>body{font:16px/1.5 system-ui,sans-serif;max-width:870px;margin:2rem auto;padding:0 1rem;color:#172438}'
        'section{margin:2rem 0}svg{display:block;width:100%;height:auto}</style>',
        '<h1>Winter underprediction cases</h1>',
        f'<p>{len(cases)} of {limit} requested cases available. Forecast model <code>{escape(primary)}</code>. '
        f'Reference <code>{escape(reference)}</code>.</p>',
        '<p>The comparison assumes completed daily aggregates were available at issuance. '
        'Publication times and historical revisions are unverified.</p>',
    ]
    if cases:
        table.extend((
            "",
            "| Rank | Target | Observed (µg/m³) | Forecast (µg/m³) | Reference (µg/m³) | Underprediction (µg/m³) |",
            "|---:|---|---:|---:|---:|---:|",
        ))
    else:
        if any(winter_event(day) for day in days):
            explanation = "The primary model had no positive underprediction among the observed winter exceedances."
        else:
            threshold = protocol["winter_quantile_ug_m3"]
            explanation = f"No holdout winter day exceeded the frozen threshold of {threshold:.2f} µg/m³."
        evidence = (
            "The ranked worst-day comparison measures underprediction on the highest observed winter days "
            "using the same dates for all models."
        )
        table.extend(("", explanation, "", f"{evidence} [Holdout metrics](../metrics.json)"))
        panels.extend((
            f"<p>{escape(explanation)}</p>",
            f'<p>{escape(evidence)} <a href="../metrics.json">Holdout metrics</a></p>',
        ))
    explanations = []
    for rank, day in enumerate(cases, 1):
        example = day.example
        target, observed = example.target_date, example.observed
        forecast, baseline = day.forecasts[primary], day.forecasts[reference]
        underprediction = -signed_error(day, primary)
        counts = station_counts(day, observations)
        origin, realized = counts[-2:]
        if None in (origin, realized):
            count_evidence = "The origin-to-target station count comparison is unavailable."
        elif origin == realized:
            count_evidence = f"The reporting count stayed at {origin} from origin to target."
        else:
            count_evidence = f"The reporting count changed from {origin} at origin to {realized} on the target date."
        peak = max(example.history)
        above_peak = observed - peak
        history_range = f"{min(example.history):.2f}–{peak:.2f}"
        available = (
            f"At issuance the seven completed daily values ranged from {history_range} µg/m³ "
            f"and ended at {example.history[-1]:.2f} µg/m³. The calendar target fell on "
            f"{target:%Y-%m-%d} (weekday {target.isoweekday()} of the ISO week). "
            + (f"The origin count was {origin}. " if origin is not None else "The origin count was unavailable. ")
            + ("The primary Ridge used only the seven PM2.5 values." if primary == "ridge_history"
               else f"The panel shows the history and station counts through origin for {primary}.")
        )
        realized_text = (
            f"The observed change from origin was {observed - example.history[-1]:+.2f} µg/m³. "
            f"The target was {abs(above_peak):.2f} µg/m³ "
            f"{'above' if above_peak > 0 else 'below' if above_peak < 0 else 'from'} "
            f"the highest history value. The model underpredicted by {underprediction:.2f} µg/m³ "
            f"and the reference error (forecast minus observed) was {baseline - observed:+.2f} µg/m³. {count_evidence}"
        )
        evidence = (
            "Station identities and station-level concentrations would help test whether "
            "network composition contributed to the jump. Timestamped meteorology would help test atmospheric explanations."
        )
        table.append(
            f"| {rank} | [{target}](panels.html#case-{rank}) | {observed:.2f} | {forecast:.2f} | "
            f"{baseline:.2f} | {underprediction:.2f} |"
        )
        explanations.extend(("", f"## {rank}. {target}", "", available, "", realized_text, "", evidence))
        panels.extend((
            f'<section id="case-{rank}"><h2>{rank}. {target}</h2>',
            case_panel(day, counts, primary, reference),
            f'<p>{escape(available)}</p><p>{escape(realized_text)}</p><p>{escape(evidence)}</p></section>',
        ))
    table.extend(explanations)
    table.extend(("", f"Data from [AirData.kz Open Data]({source}).", ""))
    panels.append(f'<footer>Data from <a href="{escape(source, quote=True)}">AirData.kz Open Data</a>.</footer></html>')
    return "\n".join(table), "\n".join(panels) + "\n"
