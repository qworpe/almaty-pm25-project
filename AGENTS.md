# Project guide

This file defines the engineering constraints and verification protocol for AI-assisted development. Automated tests validate changes to the pipeline, and numerical claims are regenerated under `configs/frozen.toml` and checked for deterministic reproducibility.

Forecasting next-day PM2.5 in Almaty, with focus on winter pollution spikes. This non-commercial portfolio project tests whether seven days of PM2.5 history, calendar information, station counts and, subject to approval, weather available at issuance improve on simple baselines. It uses expanding-window validation and reserves target dates in 2024–2025 for final evaluation.

## Commands

Run from the repository root. The reproduction command regenerates the complete evaluation and portfolio.

| Task | Command | Available from |
|---|---|---|
| Create environment (Python 3.11+) | `python3 -m venv .venv` | M0 |
| Install | `.venv/bin/python -m pip install -r requirements.lock` | M0 |
| Audit source and data | `.venv/bin/python -m src.pipeline audit --config configs/project.toml` | M0 |
| Evaluate development baselines | `.venv/bin/python -m src.pipeline evaluate --config configs/project.toml --split development --stage baselines` | M1 |
| Evaluate development ridge | `.venv/bin/python -m src.pipeline evaluate --config configs/project.toml --split development --stage ridge` | M2 |
| Evaluate development boosting and freeze the holdout protocol | `.venv/bin/python -m src.pipeline evaluate --config configs/project.toml --split development --stage boosting` | M3 |
| Evaluate the frozen holdout | `.venv/bin/python -m src.pipeline evaluate --config configs/frozen.toml --split holdout` | M4 |
| Build the report, README and local demo | `.venv/bin/python -m src.pipeline report --config configs/frozen.toml` | M5 |
| Run tests | `.venv/bin/python -m unittest discover -s tests -v` or `.venv/bin/python -m pytest -q` when pytest is available | M0 |
| Check indentation and syntax | `.venv/bin/python -m tabnanny src tests && .venv/bin/python -m compileall -q src tests` | M0 |
| Reproduce final results | `.venv/bin/python -m src.pipeline reproduce --config configs/project.toml` | M6 |

## Global rules

- Read `AGENTS.md` first, then read only the documents needed for the current task.
- Work on one milestone at a time. At its end, run the acceptance checks, update `docs/PROGRESS.md`, `docs/LEARNING.md` and `docs/DECISIONS.md`. Record the verification results.
- Evaluate the simple baselines before building more complex models.
- Define time-ordered splits before fitting or constructing features. Use only information available at the forecast origin when constructing each row.
- Generate every quantitative claim in the README and report with a repository script. Never invent or manually enter metrics or data facts.
- Fix the random seed and store settings in configuration files.
- Obtain approval from the project author before adding dependencies or data sources or changing the research scope.
- If the data contradict the plan, report the discrepancy and propose options. Do not guess.
- Use notebooks for exploration only. Keep reusable logic in `src/`.

## Document index

- [Plan](docs/PLAN.md) · read this when: starting a milestone, checking its scope or verifying completion.
- [Data](docs/DATA.md) · read this when: acquiring, auditing, cleaning or splitting the source data.
- [Modeling](docs/MODELING.md) · read this when: constructing features, choosing baselines or fitting models.
- [Evaluation](docs/EVALUATION.md) · read this when: running validation, opening the holdout or interpreting errors.
- [Engineering](docs/ENGINEERING.md) · read this when: implementing the pipeline, tests or reproduction workflow.
- [Demo](docs/DEMO.md) · read this when: building or verifying the public-facing view.
- [Report](docs/REPORT.md) · read this when: assembling the report or README.
- [Learning](docs/LEARNING.md) · read this when: reviewing a milestone or preparing to defend the work.
- [Decisions](docs/DECISIONS.md) · read this when: checking the rationale, alternatives or approval status.
- [Progress](docs/PROGRESS.md) · read this when: resuming work or handing it to another session.
