# Learning and defense questions

Use these five questions per milestone to explain the work without reading code. The answers describe the planned method. After each milestone, revise its answers using actual audit findings, decisions and results. Cite the relevant generated artifacts and retain uncertainty where evidence is missing.

## M0 · Data audit

1. **What does a row represent?** The publisher averages geographic cluster averages for an Almaty day defined in `Asia/Almaty`. The canonical fields use the reported concentration in µg/m³ and the reported number of stations.
2. **How do you tell a missing day from a missing value?** The audit compares the dated rows to a complete calendar. It found three absent project dates in June 2022 and no missing concentration or station-count cells on dated rows. All holdout dates pass the seven-day history check.
3. **Why keep unusually high concentrations?** Valid high days are essential to the question. A development-only Tukey fence marks unusual magnitudes for review and leaves the series intact.
4. **What did the count history establish?** The annual median increased to 29 in 2020 and later fell to 9 in 2025. These changes flag coverage shifts. Counts cannot identify station turnover or assign a spike to a network change.
5. **What can a checksum verify?** It verifies the same compressed archive was read. It cannot verify what was available historically because the exporter backfills and revises old rows and provides no daily availability timestamps.

The locally generated audit at `reports/audit.md` records the counts and schema.

## M1 · Evaluation and baselines

1. **What does each baseline predict?** Persistence carries day `t` forward. The seven-day mean averages `t-6` through `t`. Weekly seasonal naive uses `t-6`, which has the same weekday as target `t+1`.
2. **What made the M1 window expanding?** Each training window started on the first archived date and ended the day before that year's 2020–2023 validation block. During validation, each forecast used observations through its own prior day.
3. **Why did all baselines lose the same dates in 2022?** Three targets were absent and seven subsequent targets had at least one missing history day. Requiring the same complete seven-day window makes the comparison paired.
4. **How did you avoid threshold leakage?** Classify each validation forecast and observation using a cutoff computed from that fold's eligible training winter targets. Pool those classified events and keep the holdout outside both fitting and scoring in M1.
5. **Which baseline won and what did winter show?** Persistence had the lowest pooled MAE overall and in winter. All baselines missed the three winter days above their fold-specific high thresholds, so the observed recall is zero with very small support.

Sources for the M1 answers are the [metrics CSV](../reports/development/baselines.csv) and [coverage JSON](../reports/development/baseline_coverage.json).

## M2 · Ridge

1. **What changed across the four variants?** Start with completed day `t` only. Then add the six earlier days, add target-date weekday and annual cycle, and add station count and its prior-day change.
2. **What does ridge regularize and how was alpha selected?** Ridge penalizes large coefficients, which helps with correlated lags. For each feature set, select alpha by pooled development MAE. Break ties by lower RMSE and then larger alpha.
3. **Why fit preprocessing within each fold?** Validation values would otherwise influence the scaler and station medians. Apply the training-fitted transformations at prediction time and retain explicit missing-count indicators.
4. **Did adding features help?** Seven-day history reduced pooled MAE relative to both today's-value ridge and persistence. Calendar and station features increased pooled MAE relative to their preceding variants.
5. **Can you claim that ridge handles winter spikes better?** Its MAE improved across winter days. Every variant missed all three fold-local winter quantile exceedances, and their MAE on those specific days was higher than persistence. The same development folds selected alpha and summarized scores. The reserved holdout will give the final comparison.

Sources for the M2 answers are the [ridge metrics](../reports/development/ridge.csv), [ridge selection artifact](../reports/development/ridge_selection.json) and [baseline metrics](../reports/development/baselines.csv).

## M3 · Boosting and weather

1. **What did boosting add?** Trees can learn nonlinear thresholds and interactions. The histogram implementation used the same raw history, calendar and stations as the full ridge variant and handled missing values natively.
2. **How did you choose its settings?** Compare the fixed grid by pooled development MAE. Break ties by RMSE, then fewer allowed leaves, then the fixed grid order. Disable automatic early stopping to keep validation chronological.
3. **Which candidate did you select for the holdout?** Seven-day ridge had the lowest pooled development MAE of the learned models. Persistence was the strongest baseline. Boosting beat full-feature ridge and persistence on pooled MAE, while seven-day ridge had lower pooled MAE than boosting.
4. **Why exclude Open-Meteo weather from the frozen evaluation?** Reanalysis is retrospective. The documented forecast archives did not cover the full development schedule with verifiable historical release times, and direct endpoint access was blocked by the environment proxy.
5. **What is frozen before M4?** The source snapshot, dates, feature configurations, selected hyperparameters, primary and reference candidates, thresholds, common eligibility and scoring rules. Refit learned candidates once on eligible development targets before scoring the holdout.

Sources for the M3 answers are the [selection artifact](../reports/development/model_selection.json), [frozen protocol](../configs/frozen.toml) and [weather source review](DATA.md#optional-weather-source-review).

## M4 · Spikes and errors

1. **Why use two thresholds?** The WHO reference marks a daily guideline exceedance. The winter development quantile isolates locally high concentrations.
2. **What do precision and recall measure?** Precision is the share of predicted events that occurred. Recall is the share of actual events the model detected.
3. **What does the worst-day underprediction share measure?** Among the same highest observed winter days, it is the fraction for which the model predicted a value below the observation.
4. **How are five cases chosen?** Rank qualifying winter high events by the frozen primary model's positive observed-minus-predicted error and break ties by earlier date.
5. **Can you estimate how many spikes were caused by network changes?** You can count coincidences and repeat scores on constant-count dates. Causal attribution would require station identities and comparable station-level records.

In M4, the primary Ridge lowered overall MAE. Zero winter days met the
frozen high-event definition, leaving event-conditioned MAE undefined and
no qualifying cases. The ranked worst-day comparison still describes
underprediction on the most polluted winter days. View the
[support and paired errors](../reports/holdout/metrics.json) and the
[stable-count comparison](../reports/holdout/network_sensitivity.csv).

## M5 · Communication

1. **What does the demo show?** A historical origin, its seven-day input history and the target forecast, observed result and persistence reference.
2. **How do you verify a displayed value?** Match the selected target date to exported prediction and input rows and check labels and units.
3. **How are reported numbers generated?** The report and README renderer reads saved audit, configuration and evaluation artifacts and fails on missing values.
4. **What should you write if spikes are missed?** State the baseline comparison, direction and magnitude of the error, event support and the evidence from individual cases.
5. **Why include attribution and usage terms?** Readers need the data provenance and the scope in which the source and derived outputs can be used.

The report illustrates the gap between the overall gain and errors on the
highest winter days. The date viewer shows the primary forecast, persistence
and observed outcome for a selected target. Its browser checks use a real
ordinary date and a synthetic high-event and excluded-date fixture.

## M6 · Reproduction

1. **What is needed for a clean rerun?** The repository revision, pinned Python dependencies, configuration and a checksum-verified source archive.
2. **What does the seed control?** It fixes stochastic operations that accept it. Exact dependency versions, data ordering and configuration also matter.
3. **What should match between repeated runs?** Scoring dates, selected settings and text metrics should match in the pinned environment. Run timestamps may differ.
4. **How do you test leakage?** Change data after an origin and verify earlier features and forecasts are fixed. Change holdout outcomes and verify model selection and the fitted threshold are fixed.
5. **How can someone trace a result?** Follow the report value to its generated artifact, the reproduction command, configuration, source checksum and commit identifier.


The reproduction command validates the development-selected settings against
the approved protocol before scoring the holdout. Artifact hashes and
selection settings are grouped under `reproduction` in the run manifest.
The `execution` section records the Git revision, package versions and
measured wall-clock time for the run.
