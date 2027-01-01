# hk-gov-reports

Turning Hong Kong government PDF/CSV reports into tidy, queryable data and small web maps.

First datasets: **Hong Kong Police crime statistics, 2014–2025** (`data/hk_gov_stats.sqlite` + `docs/index.html` POC), **EPD AQHI air quality, 2013–2026** (`data/hk_epd_air.sqlite`), and one consolidated file for every department built so far: **`data/hk_gov_reports.sqlite`** (police, EPD, RVD, FSD, WSD, ICAC + a `sources` table). See [SOURCES.md](SOURCES.md) for the department-by-department inventory of what is built, verified and next.

> Status: proof of concept. Not an official publication; figures are transcribed from public sources and may lag the published reports.

## What is in the database

`data/hk_gov_stats.sqlite` (SQLite 3):

| table | columns | source |
| --- | --- | --- |
| `annual_year` | 2014–2024 by crime type (overall, violent, deception, robbery, burglary, theft, drug, …) | `crime_details.csv`, data.gov.hk / HKPF |
| `monthly` | year, month, overall, violent (Jan 2022 – Dec 2024) | `crime_details_overall.csv` |
| `region_total` | 6 police regions × 2023, 2024, 2025 | Appendix 8 of the Hong Kong Police Review 2024 and 2025 (PDF text layer) |
| `category` | crime type × 2024, 2025 (parsed subset of Appendix 8) | Hong Kong Police Review 2025 |
| `meta` | 2025 headline figures (overall, violent, deception, detection rate) | Hong Kong Police Review 2025 |

The 2025 annual row in `annual_year` only carries the headline figures that the open-data CSV does not yet publish (overall 89,137; violent 8,823; deception 43,212).

## Rebuild

```bash
python3 scripts/build_db.py
```

It reads `data/raw/` (download them with the commands below) and rewrites `data/hk_gov_stats.sqlite`, `docs/data.json` and `docs/index.html` (data is inlined).

```bash
cd data/raw
curl -sLO https://www.police.gov.hk/info/doc/crime_details.csv
curl -sLO https://www.police.gov.hk/info/doc/crime_details_overall.csv
curl -sLO https://www.police.gov.hk/info/doc/crime_situation_comparison_en.csv
# appendix 8 of the annual reviews, as text
pdftotext -layout <review-2025.pdf> review2025.txt   # excerpt to hkpr2025_app08.txt
pdftotext -layout <review-2024.pdf> review2024.txt
```

## Known limitations

- Police regions are six operational regions, not the 18 administrative districts. No official region boundary polygons have been found; the POC plots region totals as bars, not a choropleth.
- The 2025 crime-type breakdown covers 47 of the 64 Appendix 8 rows (rows whose numbers wrap in the PDF text layer are skipped rather than guessed); about 96% of the total.
- The 2025 "murder and manslaughter" figure (194) includes the 168 deaths of the Tai Po Wang Fuk Court fire, as footnoted in the review.
- The open-data CSV is published with a lag; 2025 figures come from the review PDF only.

## Sources

- Hong Kong Police Force open data (data.gov.hk): <https://data.gov.hk/en-data/dataset/hk-hkpf-stat-crm-stat-detail>
- Hong Kong Police Review 2025: <https://www.police.gov.hk/info/review/2025/tc/Hong_Kong_Police_Review_2025.pdf>
- Hong Kong Police Review 2024 appendix 8: <https://www.police.gov.hk/info/review/2024/resources/pdf/en/hkpf_13_en/08.pdf>

## EPD air quality database

`data/hk_epd_air.sqlite` (built by `scripts/build_epd.py`):

| table | columns |
| --- | --- |
| `aqhi_station_month` | station, year, month, mean AQHI, p95, hours ≥ 7, valid hours |
| `station` | name, lat, lon (CSDI Air Quality Monitoring Network) |

Source: data.gov.hk `hk-epd-airteam-past-record-of-air-quality-health-index-en`, 151 monthly CSVs (2013-12 → 2026-06, 18 stations, hourly). North and Southern start Jul 2020; Tseung Kwan O starts Mar 2016; Tap Mun starts Dec 2013.

## Consolidated database

`data/hk_gov_reports.sqlite` (`python3 scripts/build_depts.py`):

| table | contents |
| --- | --- |
| `police_*` | crime tables copied from `hk_gov_stats.sqlite` |
| `epd_aqhi_station_month`, `epd_station` | AQHI station-month summary, station coordinates |
| `rvd_rent_monthly`, `rvd_price_monthly` | private domestic average rents and prices, Class A/B/C × HK/Kowloon/NT, monthly 1999-01 → 2026-11 |
| `fsd_fire_monthly` | fires by classification, monthly 2019-01 → 2025-12 |
| `wsd_water_annual` | fresh water supply (Dongjiang, local yield, total) 2014–2025 |
| `icac_caseload` | ICAC annual caseload (2025 only) |
| `sources` | department, dataset, URL, retrieval date, row count |

`rvd_*` values flagged `remark='P'` are provisional. FSD classification counts are city-wide, no geography.

## Raw harvest across departments

`python3 scripts/harvest_csv.py` adds ~55 raw tables (`d_<dept>_<slug>`) from 15 departments' data.gov.hk CSV packages (AFCD, BD, DH, EDB, EMSD, ICAC, ImmD, IPD, ITC, LCSD, REO, SWD, TD, UGC, WSD). Columns are TEXT, the header becomes the column names, and `harvest_log` keeps every source URL with its row count and status. C&SD, FSD, Housing and LCSD are not loaded yet because their resources are XML/XLS/ZIP rather than CSV.

## Full open-data harvest (2027-01, v2)

- `scripts/harvest_manifest.py` → `data/manifest.json`: 3,905 packages scanned, 2,604 with an English CSV.
- `scripts/harvest_all.py` → `data/hk_gov_open_data.sqlite`: 1,609 tables, ~1.83 M rows (`d_<dept>_<slug>_<hash4>`). 253 MB, too big for git: download `hk_gov_open_data_v2.sqlite.gz` from release `harv-2027-01-v2`.
- Unpacked ZIP/gzip, decoded UTF-16/Big5, detected header rows, full-width columns, hashed table names.
- Not loaded: 711 HTML responses (694 = C&SD JS-driven `web_table` pages), 263 HTTP 403, 8 TLS errors, 6 zip-without-CSV, 2 >20 MB, 2 too many columns, and all XLS/XLSX/JSON/XML resources.

## Second-pass harvest (v3)

`python3 scripts/harvest_other.py` adds 624 tables from JSON / XML / XLSX / XLS resources (packages that have no CSV): 2,258 tables and ~2.38 M rows in `data/hk_gov_open_data.sqlite` (412 MB; gzip asset `hk_gov_open_data_v3.sqlite.gz` on release `harv-2027-01-v3`, 81 MB). `harvest_other_log` records every attempt. Needs `openpyxl` and `xlrd` for spreadsheets.

## Tidy layer — `data/hk_gov_tidy.sqlite`

Built by `python3 scripts/build_tidy.py` from the curated tables in `hk_gov_reports.sqlite`.

| table | columns |
| --- | --- |
| `dim_district` | id D01–D18, name_en, name_tc, name_sc, region (HK/KLN/NT) |
| `measures` | topic, metric, label_en, label_tc, unit |
| `fact` | topic, metric, period (`2014` or `2026-11`), period_type (`year`/`month`), area, district_id, detail, value, unit, source |

`scripts/build_tidy_district.py` appends district-level snapshots (period 2027-01, period_type `snapshot`) joined to `dim_district.id`: `schools` (216 rows: 18 districts × school type), `lcsd_venues` (166), `metered_parking` (53: district × vehicle type), `lph_units` (6 districts with light public housing).

12,152 fact rows over 9 topics. Topics from `build_tidy.py` use area names ("Hong Kong", the three RVD regions, six police regions) with district_id NULL; the district topics carry `district_id` D01–D18. `detail` holds the extra dimension (crime type, RVD class A–E, fire classification, school/venue type, vehicle type).

## District batch 2

`scripts/build_tidy_district2.py` adds three more district-level topics (all joined to `dim_district.id`):

- `poverty` — C&SD Hong Kong Poverty Situation Report, 2009–2020, 12 years × 18 districts: `population`, `poverty_persons` and derived `poverty_rate_pct`, each split by policy scenario in `detail`.
- `hawker` — FEHD hawker licences by district × licence type (17 districts; one district has none).
- `building` — BD building records by district × decade (1940s–2020s) × building type (Residential/Composite, Office/Commercial, Industrial, Others).

Tidy DB now has 15,067 fact rows over 12 topics.

## District batch 3 — counts of list datasets

`scripts/build_tidy_district3.py` counts 7 more list-type datasets by district (period 2027-01, snapshot): public markets (822), registered vehicle repair workshops (1,499), kindergartens in the Education Scheme (761), LCSD outdoor fitness equipment (714), rural representatives (711), public payphones (685). Dropped: HA "public rental housing stock" (the file only covers Sai Wan Estate in Central & Western), DH pharmacies, BD demolished buildings, 4 OFCA payphones outside any district. District names needed canonicalising: "... DISTRICT" suffix stripped, "Yau Tsim"/"Mong Kok" → Yau Tsim Mong, "Wanchai" → Wan Chai. Dropped from this batch: DH pharmacies (sub-district localities), BD demolished buildings (HK/KN/NT region codes), OFCA payphones in "Hong Kong Port Area" (4 rows unmatched).

Tidy DB: 15,167 fact rows, 19 topics.
