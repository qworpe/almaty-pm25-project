# Decision log

The entries below are proposals recorded before M0. Review decisions that depend on the data after the relevant audit. Add a dated entry when a decision changes, including evidence and its effect on earlier results.

| Milestone | Proposed decision | Reason | Alternative considered |
|---|---|---|---|
| M0 | Use the daily AirData.kz city aggregate and pin the verified archive. | It matches the city-level research question and can be reproduced from a recorded revision and checksum. | A station-level study would need verified station histories and a different scope. |
| M0 | Use completed day `t` subject to evidence of publication timing. | The question assumes today's aggregate is known. | An earlier cutoff using data through `t-1` changes the available inputs and requires an owner decision if timing fails. |
| M1 | Split by target date and reserve 2024–2025. | Rolling historical forecasts approximate the order in which information becomes available. | Random cross-validation can train on future labels relative to a forecast. |
| M1 | Use weekly seasonal naive and common complete seven-day PM2.5 input support. | Weekly recurrence uses the same time window as the other history forecasts and shared support makes comparisons paired. | Annual seasonal naive requires older dates and more exclusions. Per-model date sets can confound comparisons. |
| M2–M3 | Use ridge followed by histogram gradient boosting, with a fixed CPU grid. | The model families expose interpretable linear gains and test modest nonlinear interactions. | LightGBM adds a dependency. Deep learning adds complexity outside current scope. |
| M3 | Make weather an explicit owner-approved experiment after checking availability. | Archived observed weather can arrive after issuance and falsely improve results. | Plugging realized next-day weather into the primary models would change the information set. |
| M4 | Pair a WHO reference exceedance with a development winter quantile and stable-count diagnostics. | Each threshold answers a distinct question. Count diagnostics test sensitivity to one observable marker of network change. | Selecting a threshold from holdout results biases evaluation. Treating counts as a complete record of station membership overstates their meaning. |
| M5 | Generate a static historical demo. | A date selector and precomputed predictions cover the presentation needs with no app framework or live model. | Streamlit or Gradio adds runtime setup for the same historical view. |

## M0 audit decisions

| Decision | Status and reason | Alternative considered |
|---|---|---|
| Pin the archive revision and gzip checksum. | Applied. The moving URL includes later dates. The original count is reproduced by the existing project cutoff. The audit records both scopes. | Pinning a moving URL alone would lose reproducibility. |
| Use the standard library and Python 3.11 or later. | Applied. Python 3.12 is available in the execution environment. Standard-library tests and syntax and indentation checks allow the audit with no new packages. | Installing Python 3.11, pytest and Ruff for M0 would add tooling beyond what this audit needs. |
| Interpret historical PM2.5 and station counts conditional on the final snapshot. | Approved for M1 as a retrospective information assumption. Publisher notices confirm retrospective changes, and no daily issuance metadata is available. | Require point-in-time snapshots with known release timestamps. A one-day lag on revised data alone would not establish that vintage. |
| Cache raw data locally and record the incomplete upstream terms review. | Applied. The publisher's notice and OpenAQ data terms were accessible. WAQI and KazHydroMet terms could not be confirmed via the environment proxy. | Including raw data or a public data viewer would require resolving the applicable terms. |

## M1 baseline decisions

| Decision | Reason | Alternative considered |
|---|---|---|
| Evaluate four annual blocks on common eligible dates with complete seven-day PM2.5 history. | The chronological blocks and eligibility mask make paired comparisons possible without filling gaps. | Evaluating persistence on additional dates would make model rankings partly depend on coverage. |
| Compute each validation cutoff from that fold's training winters. | A validation outcome cannot move its own event threshold. Pooled event counts combine fold-local classifications. | A single pooled development threshold for all validation folds would let later development outcomes affect earlier labels. |
| Keep persistence as the provisional reference by pooled development MAE. | It had the lowest overall error among the three baselines. The winter event results have sparse support. | Choosing a reference based on the small observed set of extreme validation days would be unstable. |

## M2 ridge decisions

| Decision | Reason | Alternative considered |
|---|---|---|
| Use scikit-learn Ridge with the SVD solver and fold-local preprocessing. | The owner approved scikit-learn. SVD yields deterministic fits and handles correlated lags and redundant weekday indicators. | Stochastic optimization would add seed-sensitive behavior and solver settings to a small linear problem. |
| Select alpha independently for each of the four feature sets by pooled development MAE. | Identical scoring dates allow feature comparisons, while independent tuning allows each feature set to use suitable regularization. | Requiring one alpha for all feature sets would make feature effects depend on a regularization choice made for a different design matrix. |
| Carry the history-only ridge forward as the lowest-MAE M2 variant. | It improved pooled development MAE over persistence. Additional calendar and station features did not improve pooled MAE. All variants missed the sparse winter exceedances, so the comparison remains open for M3 and the holdout. | Choosing a variant from winter exceedance recall alone would tie every M2 variant at zero on three events. |

## M3 boosting and freeze decisions

| Decision | Reason | Alternative considered |
|---|---|---|
| Evaluate the fixed histogram boosting grid on the full history, calendar and station input block. | It permits a matched-feature comparison with the full ridge variant. A fixed iteration count keeps fitting inside each chronological training fold. | Automatic early stopping can use a randomly selected validation subset. |
| Freeze seven-day ridge as primary and persistence as reference. | Each had the lowest pooled development MAE in its family of learned models or baselines. Boosting stays in the final comparison. | Choosing by error on the three development winter exceedances would make the primary choice depend on very sparse events. |
| Freeze a weather-free evaluation. | Open-Meteo reanalysis does not establish issuance availability. The forecast archives lack verified access and sufficient documented point-in-time coverage for the planned folds. | An approved archive with verified run release dates and adequate history could support a paired experiment within a separate scope decision. |


## M4 holdout decisions

| Decision | Reason |
|---|---|
| Use frozen training and scoring settings for all holdout comparisons. | The development-selected primary and reference determine the declared success criteria. Holdout errors, including sparse winter high events, do not select or refit models. |
| Treat target-day station counts as retrospective diagnostics. | Features stop at the forecast origin. Known constant counts across all eight days define the sensitivity subset. |
| Track aggregate holdout reports and generate observation-level artifacts locally. | The prediction CSV and winter panels contain daily observations. Upstream redistribution terms remain unresolved. |


## M5 communication decisions

| Decision | Reason |
|---|---|
| Generate the PDF and README from committed aggregate artifacts. | The narrative values trace to the frozen configuration, audit, development comparisons and holdout results. |
| Generate the self-contained date viewer locally. | Its embedded dated concentrations are subject to the upstream distribution review. The viewer does not require an external service or front-end dependencies. |
| Show the ranked worst-day comparison and report zero qualifying case panels. | The frozen winter event threshold defines case eligibility. The worst-day comparison describes large winter errors on the available support. |


## M6 reproduction decisions

| Decision | Reason |
|---|---|
| Verify the reconstructed protocol against the approved file before publishing results. | A mismatch requires owner review before holdout scoring. The reproduction command leaves the approved configuration file untouched. |
| Keep artifact hashes separate from execution metadata. | The recorded timings and checkout details describe a particular run. The artifact hashes identify the reproducible outputs. |
| Keep the pinned archive and observation-level artifacts local. | The publisher requires attribution and lists upstream terms. The direct WAQI and KazHydroMet terms checks remain unavailable in the execution environment. |
