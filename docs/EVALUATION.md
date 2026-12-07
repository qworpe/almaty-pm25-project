# Evaluation

## Rolling origins and final holdout

The research protocol specifies a retrospective comparison on the pinned revised snapshot. At the local midnight beginning the target date, treat only observations dated through the previous day as available. The evaluation tests performance conditional on that assumption. Historical release times and exact values available at issuance remain unknown.

- Split by target date using [Data](DATA.md). For each development fold, train on eligible rows before the validation block whose labels were available at its first forecast origin. Refit preprocessing and models from scratch per fold. Predict the block one day at a time using observed history through each origin and fixed fold parameters.
- Evaluate every model and baseline on identical eligible target dates within each split. Publish date coverage, excluded dates and reasons, fold sizes and the configuration used. Pool predictions across dates for overall metrics. Include per-fold metrics to show variability.
- M1 uses annual validation blocks from 2020 through 2023. The [metrics CSV](../reports/development/baselines.csv) gives pooled and per-fold scores. The [coverage JSON](../reports/development/baseline_coverage.json) records the common scoring dates, excluded dates and reasons, and training-only cutoff for each fold. An empty numeric cell denotes an undefined metric or a metric outside that row's scope.
- Freeze the candidate specifications, primary model, strongest baseline and scoring protocol from development. Refit candidates once on all eligible development rows available at the first holdout origin. Generate and score 2024–2025 forecasts without tuning or refitting on holdout outcomes.

M3 freezes the source, split and settings for all eight candidates in [frozen.toml](../configs/frozen.toml). The [selection artifact](../reports/development/model_selection.json) records the pooled development comparison and date ledger. Seven-day ridge is the primary model and persistence is the reference baseline. Boosting remains in the holdout comparison. The primary and winter success criteria are evaluated on the holdout with the previously frozen thresholds.

## Metrics and event definitions

- Report MAE (mean absolute error) and RMSE (root mean squared error) in µg/m³ overall and by target-date season. Use local meteorological seasons DJF, MAM, JJA and SON. Include sample size and report separate winter periods where counts permit. Identify edge periods that contain fewer than three months in the holdout.
- Define a guideline exceedance as observed daily PM2.5 strictly greater than 15 µg/m³, the WHO 2021 24-hour guideline value. Treat it as a reference for daily exceedance, with no regulatory or WHO annual compliance conclusion. [WHO global air quality guidelines](https://www.who.int/publications/i/item/9789240034228)
- Define a high-concentration event as strictly above the 95th percentile of eligible development DJF targets, using linear quantile interpolation. For development event diagnostics, use each fold's training DJF targets to compute its cutoff. Freeze the pooled development cutoff before holdout evaluation. Here, spike refers to a high-concentration day and does not require a day-over-day increase.
- For each threshold, apply the same strict comparison to forecasts to produce predicted events. Report precision, recall and F1 overall and for DJF and report DJF MAE and RMSE conditional on actual events. Include TP, FP, FN, TN and event support. Mark zero-denominator metrics undefined and publish the counts. Compute F1 as `2TP / (2TP + FP + FN)`.
- Set `N=20` before opening the holdout. Rank eligible DJF targets by observed PM2.5 descending, breaking ties by earlier date. Use the first `min(N, eligible DJF days)` as a common set. Report the share with forecast below observation, the denominator and the mean signed error `forecast - observed` for each model.

## Success and leakage checks

- Primary success is lower holdout MAE than the development-selected strongest baseline. Winter improvement requires lower holdout DJF high-event MAE than that same baseline. Report DJF RMSE, event recall and other trade-offs beside these results. Show paired differences against every baseline and counts by season and event; state when sparse episodes make comparisons fragile.
- Assert sorted and unique targets, complete calendar indexing, expanding training windows, disjoint validation blocks, and separation from holdout. Assert that each training label was available at fit time and every observational input date is at most its origin date. Check timestamps for any approved weather field.
- Mutate observations after a chosen origin and confirm earlier features and forecasts are unchanged with fixed fitted parameters. In a separate test, mutate held-out outcomes and confirm fold fits, model selection and the frozen quantile are unchanged. Confirm train-only preprocessing and exact equality of scoring dates.

## Five winter cases and station sensitivity

1. Take the frozen primary model's holdout DJF high-concentration events with positive underprediction, defined as `observed - forecast`. Select the five largest, breaking ties by earlier date. If fewer than five qualify, show all qualifying cases and disclose their number.
2. Plot the seven observed days ending at issuance, then the model forecast and realized PM2.5 at the target. Include the persistence reference, the threshold, station counts for the preceding seven days, and the target day's count identified as retrospective. Annotate underprediction in µg/m³ and list the PM2.5, station, calendar and any approved weather information that was available at issuance.
3. Inspect year and season changes in station counts and PM2.5. Compute the share of DJF high events with a known station-count change from origin to target and compare it with the share for other eligible DJF days. Publish missing-count coverage and the denominator for each share.
4. Repeat event support and comparative scores on dates whose known station count is constant from `t-6` through `t+1`. Compare concentration and error distributions across station-count regimes and include the station-feature comparison. Report the observed overlap with count changes as a proxy for potential network artifacts. Station membership can change at a fixed count and this aggregate source cannot estimate a causal artifact fraction.
5. For each case, separate what the model could have used from what became visible later. Distinguish measured errors from hypotheses and state what evidence would test each hypothesis. Report negative results and whether the cases support the same conclusion as the aggregate metrics.
