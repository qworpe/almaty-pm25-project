# Next-day PM₂.₅ in Almaty

Can recent citywide PM₂.₅ history improve a next-day forecast over carrying forward the latest observation? On the shared 2024–2025 holdout, Ridge (history) reduced mean absolute error (MAE) by **4.8%** against persistence.

| Model | Overall MAE | Winter MAE |
| --- | ---: | ---: |
| Ridge (history) | 7.23 | 13.61 |
| Persistence | 7.59 | 14.64 |
| Histogram gradient boosting | 7.56 | 14.41 |

MAE is in µg/m³. The overall comparison covers 731 of 731 calendar dates. Winter covers 181 dates in December–February. No winter day exceeded the frozen 168.86 µg/m³ high-event threshold, so winter high-event MAE is undefined. On the 20 most polluted winter days, Ridge (history) underpredicted 19 of 20 and persistence underpredicted 16 of 20.

For urban environmental monitoring, forecasts based on recent citywide aggregates provide a baseline for anticipating high-pollution days. Temperature inversions and weak winds can reduce dispersion. An autoregressive model without these predictors can miss abrupt increases until they appear in its lagged inputs. Changes in which stations report can also shift the citywide series, making station-level records and weather forecasts available at issuance important for evaluating peak forecast reliability.

## Data and evaluation

The experiment uses a pinned archive of daily citywide PM₂.₅ from AirData.kz. The development period runs from 2017-03-22 through 2023-12-31 and includes 3 missing calendar dates. Each scored target requires the preceding 7 complete calendar days. The retrospective evaluation assumes the prior day's completed aggregate was available at the local forecast origin. The archive has no historical release timestamps or revisions by forecast origin.

[Data and provenance](docs/DATA.md) · [Frozen protocol](configs/frozen.toml) · [Evaluation methods](docs/EVALUATION.md) · [Holdout metrics](reports/holdout/metrics.json)

## Run locally

Use Python 3.11 or later. Run these commands from the repository root.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m src.pipeline reproduce --config configs/project.toml
.venv/bin/python -m unittest discover -s tests -v
```

[Read the portfolio report](reports/report.pdf). The reproduction command verifies the frozen model selection, regenerates the audit and forecasts, and builds the historical date viewer at `reports/demo/index.html`. Open it locally and use the date field to inspect a forecast. The viewer carries daily observations and is generated locally pending upstream redistribution review. [Run the demo](docs/DEMO.md) · [Run manifest](reports/run_manifest.json)

## Repository map

- `src/` contains the audit, forecasting, evaluation and report generators.
- `configs/` holds the pinned source and model protocol.
- `reports/` contains generated audits, metrics, the report and document templates.
- `tests/` checks data handling, forecasting, evaluation and report generation.

Data attribution goes to [AirData.kz Open Data](https://github.com/qazybekb/AirDatakz-OpenData). This non-commercial project uses an archive distributed under CC BY-NC and upstream terms. The archive's reporting network changes over time. Station count is a proxy for that change, and the results are conditional on the retrospective information assumption. [Source license and attribution](https://github.com/qazybekb/AirDatakz-OpenData/blob/d1289a2c4b522677a9412add917ceb8e2e0a3310/README.md#license) · [Data and limitations](docs/DATA.md)
