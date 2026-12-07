# Research milestones and verification

The research and engineering milestones through M6 are complete.

## Milestone outcomes

- M0 pinned and audited the AirData.kz archive. The locally generated audit at `reports/audit.md` records coverage, station-count changes and provenance.
- The research protocol defines a retrospective comparison conditional on completed daily aggregates being available at issuance. Historical vintages and latency remain unverified.
- M1 and M2 established the baseline and ridge comparisons on shared expanding development folds. See [baseline metrics](../reports/development/baselines.csv) and [ridge metrics](../reports/development/ridge.csv).
- M3 evaluated the histogram gradient boosting grid on the same dates. [Boosting metrics](../reports/development/boosting.csv) and the [selection artifact](../reports/development/model_selection.json) record the results and scoring dates.
- The [frozen protocol](../configs/frozen.toml) selects seven-day ridge as primary and persistence as reference. It includes all eight candidates, the development-only winter threshold, eligibility and scoring rules.
- The [weather review](DATA.md#optional-weather-source-review) documents the decision to exclude weather inputs from the frozen evaluation. The documented archives lack the verified availability and coverage required for the planned folds. No additional source was added.
- M4 refit the frozen candidates and scored the shared 2024–2025 dates. See the
  [holdout metrics](../reports/holdout/metrics.json) and
  [station-count diagnostics](../reports/holdout/network_sensitivity.csv). The
  primary Ridge improved overall MAE. The holdout had zero days above the
  frozen winter threshold, leaving the winter high-event criterion undefined
  and zero qualifying case panels. Use the holdout command in [AGENTS.md](../AGENTS.md) to generate
  the daily predictions, winter case table and panels locally.
- M5 generated the [README](../README.md), [portfolio report](../reports/report.pdf) and a local date viewer. The report uses the generated M4 aggregates. The viewer combines the frozen dated predictions with history from the checksum-verified archive. See [Demo](DEMO.md) for local use.
- M6 added the end-to-end reproduction command. It verified the frozen
  selection and regenerated the audit, development metrics, holdout and
  portfolio. The [run manifest](../reports/run_manifest.json) records the
  checked-out revision, runtime, dependency versions and output hashes.

## Data availability and distribution

- The publisher's CC BY-NC notice and OpenAQ data terms were checked. The environment proxy blocked direct checks of WAQI and KazHydroMet pages. Resolve applicable upstream terms before external data redistribution.
- This portfolio snapshot contains code, documentation and aggregate results. The reproduction command generates the detailed audit, cached archive, dated predictions, case exports and historical viewer locally.
