# Milestone plan

The implementation budget is 78 hours. Weekly availability, laptop specifications and Python experience are still unspecified. Plan for a CPU-only workflow and schedule individual weeks once those inputs are known. Complete one milestone per approval cycle. At the end of each milestone, run its acceptance checks and the test and lint commands in [AGENTS.md](../AGENTS.md), update the progress, learning and decision logs, commit, and pause.

The commands below are interfaces to implement in their respective milestones. Run them from the repository root after setup.

## M0 · Data audit (8 hours)

**Goal.** Establish what the source actually contains and whether it supports the proposed forecast.

- [ ] Verify license and upstream notices, resolve an immutable revision where possible, download the gzip and record its checksum and provenance.
- [ ] Audit headers, units, date convention, row and date counts, duplicates, calendar gaps, invalid or missing values, extreme values and station-count history. Check 2024–2025 date coverage and seek evidence of availability at issuance. Keep concentration exploration within development.
- [ ] Create `configs/project.toml`, `requirements.lock`, `.gitignore`, `src/pipeline.py`, `src/data.py`, `tests/test_data.py`, `reports/audit.json` and `reports/audit.md`. Cache the download locally under `data/raw/`.
- [ ] Run `.venv/bin/python -m src.pipeline audit --config configs/project.toml`. Accept when it recreates the manifest and audit from the cached archive and the audit explicitly compares source claims with observed values, including the count of distinct and usable holdout dates. If verification fails or contradicts the plan, record the evidence and proposed options, and pause before adopting a resolution.

## M1 · Evaluation and baselines (10 hours)

**Goal.** Establish a reliable comparison before model fitting.

- [x] Freeze dates and eligibility rules, create expanding development folds, and implement persistence, the seven-day mean and weekly seasonal naive. Implement continuous metrics and threshold scoring.
- [x] Create `src/splits.py`, `src/features.py`, `src/baselines.py`, `src/metrics.py`, their tests, `reports/development/baselines.csv` and `reports/development/baseline_coverage.json`.
- [x] Run `.venv/bin/python -m src.pipeline evaluate --config configs/project.toml --split development --stage baselines`. Accept when all three baselines have identical scoring dates, each fold precedes the holdout, and tests match hand-calculated lag and metric examples.

## M2 · Ridge and feature comparisons (10 hours)

**Goal.** Measure the incremental value of recent history, calendar and station information in a linear model.

- [x] Implement ridge variants with today only, full history, history plus calendar, and history plus calendar and station features when the audit supports their availability. Fit transformation parameters on each fold's training rows.
- [x] Create `src/models.py`, `tests/test_models.py` and `reports/development/ridge.csv`. Record model settings and paired out-of-fold results in `reports/development/ridge_selection.json`.
- [x] Run `.venv/bin/python -m src.pipeline evaluate --config configs/project.toml --split development --stage ridge`. Accept when each approved variant yields deterministic predictions on baseline dates, leakage tests pass, and the results show the direction and magnitude of each incremental comparison.

## M3 · Boosting and weather gate (14 hours)

**Goal.** Test nonlinear gains and freeze the final evaluation protocol.

- [x] Add histogram gradient boosting and evaluate the fixed CPU grid. Compare ridge and boosting against the baselines on the same development dates.
- [x] Check a candidate weather provider's availability, usage and attribution terms, point-in-time feasibility and expected effort. Record the go/no-go recommendation. If the owner approves a feasible weather experiment, test it on development data with a paired comparison and use the same time-availability tests. Pause for a scope decision if it cannot fit this allocation.
- [x] Produce `reports/development/boosting.csv`, `reports/development/model_selection.json` and `configs/frozen.toml`. Record the weather decision in the decision log.
- [x] Run `.venv/bin/python -m src.pipeline evaluate --config configs/project.toml --split development --stage boosting`. Accept when development selection reproduces from the saved configuration, results include matching dates, and the frozen configuration identifies the primary model, reference baseline, development-derived quantile cutoff and scoring rules.

## M4 · Holdout, spikes and five winter cases (14 hours)

**Goal.** Measure generalization and inspect large miss events.

- [x] Score frozen candidates and baselines on 2024–2025. Report overall, seasonal, threshold and worst-day results and network-count sensitivity.
- [x] Render the five largest underpredictions selected by the agreed winter case protocol and explain each in µg/m³ using the information that was available at issuance.
- [x] Create `src/analysis.py`, `tests/test_analysis.py`, `reports/holdout/predictions.csv`, `reports/holdout/metrics.json`, `reports/holdout/network_sensitivity.csv` and panels plus a case table under `reports/holdout/cases/`. Generate observation-level outputs locally.
- [x] Run `.venv/bin/python -m src.pipeline evaluate --config configs/frozen.toml --split holdout`. Accept when predictions cover identical eligible dates, metrics include their support, and the generated panels match the ranked cases. Disclose a smaller eligible case count if applicable.

## M5 · Demo, report and README (14 hours)

**Goal.** Make the experiment easy to inspect and explain.

- [x] Generate the static date viewer, a 4–6 page report and a concise README. Include attribution, winter results, limitations and any negative findings.
- [x] Create `src/reporting.py`, narrative templates under `reports/templates/`, `reports/demo/index.html`, `reports/report.pdf` and `README.md`. Agree on any new package before adding it.
- [x] Run `.venv/bin/python -m src.pipeline report --config configs/frozen.toml`. Accept when the demo checks in [Demo](DEMO.md) pass, report length is 4–6 pages, links resolve, and every quantitative claim has generated provenance.

## M6 · Reproducibility and final checks (8 hours)

**Goal.** Regenerate the portfolio from the pinned input and a clean checkout.

- [x] Complete the reproduction command, review commit contents for redistribution permissions and record the environment and runtime.
- [x] Create `tests/test_reproduce.py` and a final run manifest at `reports/run_manifest.json`. Update the setup and commands in `README.md` and `AGENTS.md) to match actual behavior.
- [x] From a clean checkout, install from the lock file and twice run `.venv/bin/python -m src.pipeline reproduce --config configs/project.toml`. Accept when both runs finish, recreate scoring dates, model selections and text metrics exactly, and the acceptance, test and lint checks pass.
