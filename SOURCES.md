# Source inventory — HK government annual reports and statistics

One row per candidate dataset for the reports programme. "DB" means a table already built in this repo.

**Consolidated DB:** `data/hk_gov_reports.sqlite` holds every department's tables in one file (prefixed `police_`, `epd_`, `rvd_`, `fsd_`, `wsd_`, `icac_`) plus a `sources` table listing each department, dataset, source URL, retrieval date and row count. Rebuild with `python3 scripts/build_depts.py` (which copies the police and EPD tables from their own build scripts' output).

| # | Department | Report / dataset | Shape | Geography | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | Hong Kong Police Force | Crime statistics 2014–2025 + Police Review appendix 8 | annual × crime type (CSV 2014–2024, PDF 2025); monthly 2022–2024; 6 regions 2023–2025 | 6 police regions | **DB built** — `data/hk_gov_stats.sqlite` |
| 2 | Environmental Protection Department | Hourly AQHI records 2013-12 → 2026-06 (`hk-epd-airteam-past-record-of-air-quality-health-index-*`) + AQ monitoring stations | 18 stations × hourly, → station-month summary | 18 stations (lat/lon, CSDI) | **DB built** — `data/hk_epd_air.sqlite` |
| 3 | Rating and Valuation Department | Private domestic average rents (1.1M) and prices (1.2M) by class A/B/C and HK/Kowloon/NT | monthly, 1999-01 → 2026-11 | region-level (3 parts) | **DB built** — `rvd_rent_monthly`, `rvd_price_monthly` |
| 4 | Census and Statistics Department | 985 datasets; Hong Kong Monthly Digest of Statistics, 2021 Census | many tables | district / constituency in some | next candidate |
| 5 | Transport Department | Annual Traffic Census (`hk-td-sm_5-annual-traffic-census-survey-data`) + Monthly Traffic and Transport Digest (91 XLS) | annual vehicle counts by road/class; monthly key stats | road links | next candidate |
| 6 | Water Supplies Department | Annual fresh water supply 2014–2025 (`annual_quantity_of_fresh_water_supply_en.csv`) | annual CSV | none | **DB built** — `wsd_water_annual` |
| 7 | Fire Services Department | Fires by classification, monthly 2019-01 → 2025-12 (`Classification_of_Fires_eng.csv`) | monthly CSV, 16 classifications | none (city-wide) | **DB built** — `fsd_fire_monthly` |
| 8 | ICAC | Annual caseload (`04_caseload_en.csv`, 2025 only) | annual CSV | none | **DB built** — `icac_caseload` (1 row only: older years not published) |
| 9 | Audit Commission | Director of Audit's reports (2 per year, chapter per topic) | PDF only | mostly no geography | narrative, later |
| 10 | LegCo Research Office | Research briefs (ISSH) | PDF only | no geography | narrative, later |
| 11 | Ombudsman | Annual report | PDF only | no geography | skip for now |
| 12 | Home Affairs / others | 18-district profile datasets | CSV | district | candidate for boundaries |

## Notes on what "consolidate" means here

- Everything lands in one repo as `data/raw/<dept>/` (downloaded inputs) + `scripts/build_<dept>.py` (one script per department) + `data/<dept>.sqlite` (one DB file, tables named after the measure).
- Every script writes a `meta` table with source URLs and retrieval date, and prints row counts so a build is never silently empty.
- Sources are fetched from the official endpoints (data.gov.hk, department sites, CSDI); nothing is transcribed by hand.
- Where the open-data file lags the printed report (crime 2025), the PDF text layer is parsed and the gap is recorded in the README/notes instead of hidden.

## Raw harvest — `d_*` tables (not yet cleaned)

`scripts/harvest_csv.py` pulls one English CSV per package from data.gov.hk for 18 department prefixes and loads it verbatim into `data/hk_gov_reports.sqlite` as `d_<dept>_<slug>` (all TEXT columns, header row → column names). `harvest_log` records every attempt (dept, package id, title, url, rows, status).

- 56 packages loaded → 55 tables, ~8,100 rows, 15 departments: AFCD, BD, DH, EDB, EMSD, ICAC, ImmD, IPD, ITC, LCSD, REO, SWD, TD, UGC, WSD (plus the curated tables above).
- These are **raw** wide tables: units are in the header text, Chinese-only cells and "notes" rows may be present, numbers are TEXT. Clean/tidy them into long tables as each is used.
- Zero rows for C&SD, FSD, Housing Dept, LCSD: those packages' resources are not plain English CSV (XML/HTML/XLS/ZIP), so they need a different loader.
- EDB: 2 packages failed on TLS certificate verification.

## Full data.gov.hk scan (2027-01, v2)

`scripts/harvest_manifest.py` scanned **3,905** packages: **2,604** offer an English CSV resource. `data/manifest.json` holds every package id, title, formats and CSV URLs.

`scripts/harvest_all.py` (v2) loaded **1,609 tables, ~1.83 M rows** into `data/hk_gov_open_data.sqlite` (253 MB, published gzip asset `hk_gov_open_data_v2.sqlite.gz` on release `harv-2027-01-v2`). Table names are `d_<dept>_<slug>_<hash4>`.

v2 fixes: ZIP bodies unpacked (first/largest .csv inside), gzip bodies inflated, UTF-16 BOM files decoded, Big5 vs latin-1 chosen by CJK count, header row detected (titles/blank lines skipped), column width taken from every row, table names hashed so packages cannot overwrite each other. Result: 0 garbled tables (was 289), 49 tables with `c0..` columns (was 1,021), 0 name collisions (was 14).

Still not loaded: 711 responses were HTML (694 of them C&SD `web_table.html?id=…&download_csv=1` — JS-driven pages, need a browser), 263 HTTP 403 (non-`hk-` domains), 8 TLS failures, 6 zip-without-CSV, 5 empty, 2 >20 MB, 2 over SQLite's column limit, 1 404, 1 422, 1 timeout. XLS/XLSX/JSON/XML resources are not harvested at all.

## Harvest policy (agreed 2027-01)

- **A 403 or 429 means stop.** No header spoofing, no retry loops, no browser workarounds against a block; record the URL as blocked and move on.
- Only documented, public endpoints (data.gov.hk resource URLs, official JSON/CSV paths). One request per host at a time when a site is small; the bulk harvest keeps 6 concurrent streams on data.gov.hk's own CDN endpoints.
- Big JS-driven tables (C&SD `web_table`) are only worth a single official JSON path, not 694 page visits; if that path is not public, leave them out.
- Failed rows stay in `harvest_all_log` with their status so the gap is visible, never silently skipped.

## Second-pass harvest v3 — XLSX / XLS / JSON / XML (2027-01)

`scripts/harvest_other.py` handles packages with no English CSV but with other formats: 624 more tables (JSON 424, XML 118, XLSX 72, XLS 10), ~513k rows. Total: **2,258 tables, ~2.38 M rows**, DB 412 MB (release asset `hk_gov_open_data_v3.sqlite.gz`, 81 MB, tag `harv-2027-01-v3`). Log: `harvest_other_log`.

Failures in this pass: 20 HTTP 403 (left alone per policy), 12 HTTP 400, 9 TLS, 9 empty, ~30 malformed JSON/XML, 3 × 404, 2 too-big, 2 HTTP 500, 2 reset, plus single 422/503/499/timeout cases, 1/1 over SQLite column limit.

Remaining unloaded: C&SD `web_table` pages (694, JS-driven, left alone), 246 HTTP 403 (Insurance Authority 244), 587 API-format packages, GML 54, FGDB 41, GeoTIFF 21.
