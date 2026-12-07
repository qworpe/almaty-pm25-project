# Report and README

## Report outline (4–6 pages)

1. **Question and motivation** (half a page). Explain the conditional next-day forecast and why winter high-concentration days warrant separate evaluation.
2. **Data and information cutoff** (half to one page). Describe the verified source, aggregation, date coverage, available station counts, missing days and what was known at origin. Include an annual station-count figure.
3. **Methods** (about one page). Describe baseline formulas, feature blocks, model choices, expanding folds, tuning and the frozen holdout. Include a time split diagram and definitions of both event thresholds.
4. **Results** (about one page). Show matched-date MAE and RMSE overall and by season, event metrics with support, and differences relative to the strongest development baseline. Give the PM2.5 history, calendar and station feature comparisons and the weather gate outcome.
5. **Winter errors** (one to one and a half pages). Summarize worst-day underprediction and network sensitivity. Show the five case panels as a compact figure and link to full-sized panels with forecast-origin inputs, realized values and error explanations.
6. **Limitations, ethics and next steps** (half a page). Discuss reporting-network changes, uncertain issuance or revisions if applicable, sparse severe episodes, and use of historical research results for a non-commercial portfolio. Cite AirData.kz and applicable upstream terms. Identify evidence that could validate real-time forecasting or station comparability.

## README outline

- Project title and research question.
- Main finding, winter result and a single generated result table or chart. State a negative finding directly when applicable.
- Data coverage and exclusions, information cutoff, attribution and license links.
- Quickstart, commands to reproduce results and links to the report, demo and evaluation protocol.
- Key limitations and a compact repository map.

Build both deliverables from narrative templates and generated values. Render every quantitative claim in the README and report via a repository script from the source manifest, audit results, frozen configuration or evaluation outputs. Fail rendering on missing values. Keep a trace from each table and figure to its generating command and source artifact. Review the final report against the page target and open all README links.
