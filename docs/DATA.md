# Data

## Primary source

- Publisher: AirData.kz Open Data, Almaty daily PM2.5. [Compressed CSV](https://raw.githubusercontent.com/qazybekb/AirDatakz-OpenData/main/almaty/daily/pm25.csv.gz)
- Publisher license: CC BY-NC 4.0 plus terms from upstream providers. Verify the license notice and upstream terms at M0, record required attribution, and credit the source in the README. Keep use non-commercial. Track aggregate outputs and a source manifest. Keep the raw archive and dated audit examples local pending the upstream terms review. [Publisher license](https://github.com/qazybekb/AirDatakz-OpenData#license) · [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)
- Claims to verify: about 3,204 rows, March 2017 through December 2025, all 731 distinct dates in 2024–2025, and concentration and station-count fields. Report raw rows, distinct dates, absent dates, duplicate dates and missing values separately.
- Record the source URL, resolved upstream revision if available, retrieval timestamp, SHA-256 of the compressed file, exact header, units, date convention, aggregation method if documented, and known publication or revision behavior. Prefer an immutable revision for reproduction and verify the checksum before processing.

## M0 findings

- The current URL is a moving daily export. The pinned snapshot extends beyond the planned holdout. The original row claim matches the slice ending on the planned holdout end date. Dates after that cutoff are outside the planned experiment. The locally generated audit at `reports/audit.md` compares the original claims with the pinned snapshot and reports calendar gaps and usable target coverage.
- AirData.kz documents a daily city-wide mean of geographic cluster averages, in µg/m³, and a local day boundary in `Asia/Almaty`. The audit maps `value_ugm3` to `pm25_ug_m3`, and `n_stations` to `station_count`. The pinned CSV contains a calendar date, with no availability or revision timestamps. [Pinned source documentation](https://github.com/qazybekb/AirDatakz-OpenData/blob/d1289a2c4b522677a9412add917ceb8e2e0a3310/README.md)
- AirData.kz credits upstream providers and requests attribution to AirData.kz with a repository link. The publisher records retroactive changes to local day boundaries, station coverage and QC. Even an extra lag would leave the historical vintage question unresolved. For M1 the owner approved a retrospective comparison conditional on availability of the completed daily aggregates at issuance. [Publisher corrections](https://github.com/qazybekb/AirDatakz-OpenData/blob/d1289a2c4b522677a9412add917ceb8e2e0a3310/README.md#data-corrections)
- OpenAQ's data terms require attention to underlying provider terms and attribution. Direct checks of WAQI and KazHydroMet pages were blocked by the environment proxy. Keep the raw data local and resolve applicable upstream terms before sharing data or a demo that contains the observations. [OpenAQ data terms](https://github.com/openaq/docs.openaq.org/blob/HEAD/src/content/docs/about/terms.md) · [WAQI terms](https://aqicn.org/terms/) · [KazHydroMet](https://www.kazhydromet.kz/en/)

## Canonical schema

| Field | Meaning and validation |
|---|---|
| `date` | Publisher's local observation date, parsed as ISO date. Confirm timezone and daily aggregation boundary. One row per calendar date after normalization. |
| `pm25_ug_m3` | Daily city-level PM2.5 in µg/m³. Verify source units and conversion if needed. Numeric, finite and nonnegative when present. |
| `station_count` | Number of reporting stations underlying that day's record, subject to publisher definition. Integer and nonnegative when present. Audit concentration with a zero or missing count. |

M0 records the actual source headers and types before mapping them to this schema. The planned forecast origin is the local boundary between completed day `t` and target day `t+1`, with the completed aggregate assumed available at that boundary. Check availability of both today's PM2.5 and station count. The pinned archive has no publication timestamps or historical vintages. Under the approved retrospective protocol, treat the archived PM2.5 and station count for day `t` as available at the planned origin. Interpret the scores as conditional on that assumption. Real-time availability remains unverified.

## Cleaning and audit

- Preserve raw bytes. Sort and reindex to a complete daily calendar so lags refer to calendar days. Retain flags for absent rows, missing fields and invalid values. Never interpolate targets or fill inputs from future rows.
- Log exact duplicate rows and collapse them only when every source field agrees. Escalate conflicting rows, ambiguous date conventions, unverifiable units and material discrepancies before choosing a resolution.
- Audit invalid values, beginning and ending dates and missingness across the whole archive. Summarize concentration distributions, abrupt changes and extreme values on development dates during exploratory work. Retain valid extremes and examine held-out error cases after model freeze.
- Summarize station-count distributions and missingness by year and season, contiguous count regimes and large day-to-day changes. Use M4 checks to quantify how often spikes coincide with a count change. Counts alone cannot identify station replacements or causal effects.

## Time splits

Assign partitions by **target date** before fitting or building features. Development ends on 2023-12-31. The holdout spans 2024-01-01 through 2025-12-31 inclusive. Within development, use expanding training windows and consecutive annual validation blocks ending in 2023. The first validation year is 2020. Boundary rows may borrow calendar history from before the split when it was available at issuance. Earlier observed holdout values may feed later forecasts. Holdout outcomes never fit parameters, thresholds or preprocessing.

## Optional weather source review

M3 recommendation is **no-go for the frozen evaluation**. The review used Open-Meteo's published documentation source. Direct requests to the documentation and API endpoints from the execution environment failed at the proxy with HTTP CONNECT 403. Almaty responses and their completeness could not be verified. No weather data or dependencies were added.

- The free hosted API is for non-commercial purposes with documented usage limits. Data are offered under CC BY 4.0. Credit Open-Meteo, link to the license, indicate changes and include the attribution link where the data are displayed. [Terms](https://open-meteo.com/en/terms) · [License](https://open-meteo.com/en/licence) · [Pinned terms source](https://github.com/open-meteo/open-meteo-website/blob/691808fab749e040a407fb98ad85a04ad0c051e0/src/routes/en/terms/%2Bpage.svelte)
- Historical Weather API offers reanalysis. Coverage of the target dates does not demonstrate that those daily values were available at forecast issuance. Historical Forecast API stitches the first hours of successive runs, with coverage beginning around 2022 and varying by model. The stitched series cannot establish a common next-day forecast vintage across the development folds. [Historical weather](https://open-meteo.com/en/docs/historical-weather-api) · [Historical forecasts](https://open-meteo.com/en/docs/historical-forecast-api)
- Single Runs API identifies individual runs by UTC initialization. Open-Meteo distinguishes initialization from publication and documents a typical delay of four to six hours for global models. It documents IFS HRES coverage from March 2024 and most other individual runs from April 2026, after the development period. Previous Runs provides fixed lead-time offsets. Most models start in January 2024, with GFS 2 m temperature from March 2021 as one exception. Neither documented product covers the common training and validation windows. [Single Runs](https://open-meteo.com/en/docs/single-runs-api) · [Previous Runs](https://open-meteo.com/en/docs/previous-runs-api)
- If a qualified timestamped archive becomes available, budget roughly four to six hours for access and coverage validation, local-day aggregation, release-time checks, and paired development evaluation after source approval. Locating an archive with sufficient coverage is a separate open task.
