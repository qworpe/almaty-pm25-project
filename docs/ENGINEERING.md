# Engineering

## Repository layout

| Path | Role |
|---|---|
| `src/` | Importable ingestion, feature, split, training and reporting logic with CLI entry point `src.pipeline`. |
| `notebooks/` | Optional exploratory notebooks that import shared code. |
| `configs/project.toml` | Source settings, date windows, features, seed, model grids, thresholds and output paths. |
| `tests/` | Unit tests with tiny synthetic dated series and deterministic integration checks. |
| `data/raw/` | Local cached source archive. Keep raw data out of version control pending redistribution review. |
| `reports/` | Audit artifacts, evaluation tables, case figures, static demo and final report. |
| `requirements.lock` | Exact approved modeling and numerical dependency versions. |

## Environment and commands

Use Python 3.11 or later and a local virtual environment. M0 through M2 were verified on Python 3.12. Run on CPU. Propose and obtain approval for third-party packages before adding them. Ingestion, baseline evaluation and the test runner use the standard library. M2 uses the approved scikit-learn package and its pinned runtime dependencies. Keep requirements minimal and record versions with results.

Set the initial seed to `42` in TOML and pass it to stochastic operations. Use stable chronological ordering and fixed column and grid order. Record Python, platform and package versions with the source checksum, resolved configuration and commit ID. Use a small CPU grid and record runtime. Treat the setup commands in [Project guide](../AGENTS.md) as the common interface.

## Pipeline and provenance

After setup, run `.venv/bin/python -m src.pipeline reproduce --config configs/project.toml` from the repository root. The M6 command verifies or fetches the pinned source, validates the data, reconstructs baselines and development fits, applies the frozen selection protocol, scores the holdout and regenerates reports and the demo. Write intermediate artifacts under configured paths and replace completed files atomically. The command reconstructs the selection before writing reports and stops if it differs from the committed frozen protocol. It reads the committed protocol for holdout scoring. The [run manifest](../reports/run_manifest.json) separates the checkout, environment and stage timings under `execution` from the input and output SHA-256 hashes under `reproduction`. Compare the `reproduction` section and artifact bytes across runs in the pinned environment.

Use type hints at public interfaces, readable names, English comments and docstrings, and the syntax and indentation checks in the project guide. Place data and model parameters in TOML. Keep data acquisition separate from tests so normal tests run offline.

## Tests

- Ingestion tests cover gzip parsing, normalized fields, units mapping, schema rejection, gaps, invalid values and duplicate dates.
- Split tests cover boundary dates, leap day, expanding windows, fit-time label availability and common score support.
- Leakage tests cover PM2.5 lag alignment across missing days, past-only rolling windows, training-only preprocessing and held-out mutation invariants from [Evaluation](EVALUATION.md).
- Scoring tests cover hand-calculated MAE, RMSE and event metrics, strict thresholds, undefined metrics and deterministic winter case ranking.
- The M6 repeat-run check compares machine-readable results and resolves README and report numbers back to generated artifacts.
