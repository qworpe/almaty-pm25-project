# Modeling

## Forecast definition and baselines

Use a one-day-ahead regression target, PM2.5 on local date `t+1` in µg/m³, issued with the completed day `t` available under the information policy in [Data](DATA.md). Train and score one row per target date.

| Baseline | Forecast for `t+1` | Purpose |
|---|---|---|
| Persistence | PM2.5 on `t` | Measures the value of carrying forward today's level. |
| Seven-day mean | Arithmetic mean from `t-6` through `t` | Tests whether smoothing recent fluctuations improves forecasts. |
| Weekly seasonal naive | PM2.5 on `t-6`, the target's weekday one week earlier | Tests weekly recurrence using the same seven-day input window. |

## Features and comparisons

- The history block contains seven PM2.5 observations on `t-6` through `t`. The reduced model uses only PM2.5 on `t`. Keep MAE comparisons for ridge with today's PM2.5, ridge with seven-day history, ridge with history and calendar, and ridge with history, calendar and station count. Use shared dates and common scoring rules. These comparisons measure incremental predictive value within this model family.
- Encode target day-of-year sine and cosine using that target year's length, and one-hot encode target weekday with a fixed set of categories. Calendar values are known at issuance.
- Add station count on `t` and the change from `t-1` under the approved retrospective information assumption. Model missing station counts using an indicator and a median learned on training rows only. Fail clearly if an approved station feature is entirely missing in training. During analysis, compare the model with and without the station feature block.
- Require seven valid PM2.5 inputs and a valid observed target for the primary scored date set. Missing station fields alone do not remove dates. Log excluded dates and reasons. Keep this date set fixed if the approved weather experiment is feasible with missing-value handling and compare its paired results on that support.

## Fit and selection

1. Implement and score all baselines in M1.
2. In M2 fit `Ridge` in a scikit-learn pipeline, scaling numeric features with training-only statistics. Ridge gives an interpretable linear comparison while regularizing correlated lags. Search alpha over `0.1, 1, 10, 100` for each feature set using development folds.
3. In M3 fit `HistGradientBoostingRegressor` with the same core features and scoring dates. It can model nonlinear interactions with a small CPU budget. Use squared-error loss and disable automatic early stopping so no random validation split is introduced. Start with `max_iter=200`, grid `learning_rate=0.05 or 0.1`, `max_leaf_nodes=7 or 15` and `min_samples_leaf=15 or 30`. Record failures and runtime.
4. Select by pooled expanding-window development MAE. Break exact ties by lower development RMSE, then stronger ridge regularization or fewer tree leaves, then fixed configuration order. Freeze a primary model and strongest baseline by development MAE before opening the holdout. Keep all baselines and both model families in the final comparison. Freeze feature sets, preprocessing, event thresholds, date rules, grids and final-refit procedure.
5. Deep learning requires an explicit owner request. LightGBM requires owner approval.

M2 scores the selected ridge alpha for each variant on the same development folds used for selection. Use these scores to compare candidates during development. Use the reserved holdout for the final estimate. The [ridge metrics](../reports/development/ridge.csv) include fold and seasonal scores. The [selection artifact](../reports/development/ridge_selection.json) records the alpha grid, exact scoring dates and paired error deltas.

The selected boosting configuration and full grid are in the [selection artifact](../reports/development/model_selection.json). Boosting uses the same raw inputs as ridge with history, calendar and stations. It handles missing values natively and fits without scaling. It ran on one CPU thread. Across learned candidates, choose the primary model by pooled development MAE, then RMSE, then the fixed order of ridge variants followed by boosting. All candidates remain in the final comparison.

## Weather gate

Recommend go only if source terms, coverage and issue-time availability are documented and the owner approves the additional source. For example, use forecast vintages issued on or before the origin or only weather observations whose publication latency is established. Compare otherwise identical models with and without approved weather on shared dates and document missingness. Score actual next-day weather only if explicitly requested as an oracle upper-bound experiment and display it separately from deployable results.


The M3 review recorded no-go for weather in the frozen protocol. The relevant archive coverage, access limits and attribution are documented in [Data](DATA.md#optional-weather-source-review).
