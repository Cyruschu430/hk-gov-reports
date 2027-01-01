# Source inventory — HK government annual reports and statistics

One row per candidate dataset for the reports programme. "DB" means a table already built in this repo.

| # | Department | Report / dataset | Shape | Geography | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | Hong Kong Police Force | Crime statistics 2014–2025 + Police Review appendix 8 | annual × crime type (CSV 2014–2024, PDF 2025); monthly 2022–2024; 6 regions 2023–2025 | 6 police regions | **DB built** — `data/hk_gov_stats.sqlite` |
| 2 | Environmental Protection Department | Hourly AQHI records 2013-12 → 2026-06 (`hk-epd-airteam-past-record-of-air-quality-health-index-*`) + AQ monitoring stations | 18 stations × hourly, → station-month summary | 18 stations (lat/lon, CSDI) | **DB built** — `data/hk_epd_air.sqlite` |
| 3 | Rating and Valuation Department | Hong Kong Property Review + property market statistics (`hk-rvd-tsinfo_rvd-property-market-statistics`, 196 resources XLS/CSV) | annual price/rent indices, completions, stock | district for some tables | next candidate |
| 4 | Census and Statistics Department | 985 datasets; Hong Kong Monthly Digest of Statistics, 2021 Census | many tables | district / constituency in some | next candidate |
| 5 | Transport Department | Annual Traffic Census (`hk-td-sm_5-annual-traffic-census-survey-data`) + Monthly Traffic and Transport Digest (91 XLS) | annual vehicle counts by road/class; monthly key stats | road links | next candidate |
| 6 | Water Supplies Department | Annual fresh water supply, mains bursts, water quality reports (`hk-wsd-*`) | annual/multi-year CSV | district / works | candidate |
| 7 | Fire Services Department | Fire classification and calls datasets (`hk-fsd-fsd1-fsdcfire`, `fsdcauses`, `fsdfirestation`) | annual CSV | station points, some district | candidate |
| 8 | ICAC | Annual caseload, prosecuted by offence, survey findings (`hk-icac-ops_stats-annaul-*`) | annual CSV | Hong Kong total | candidate |
| 9 | Audit Commission | Director of Audit's reports (2 per year, chapter per topic) | PDF only | mostly no geography | narrative, later |
| 10 | LegCo Research Office | Research briefs (ISSH) | PDF only | no geography | narrative, later |
| 11 | Ombudsman | Annual report | PDF only | no geography | skip for now |
| 12 | Home Affairs / others | 18-district profile datasets | CSV | district | candidate for boundaries |

## Notes on what "consolidate" means here

- Everything lands in one repo as `data/raw/<dept>/` (downloaded inputs) + `scripts/build_<dept>.py` (one script per department) + `data/<dept>.sqlite` (one DB file, tables named after the measure).
- Every script writes a `meta` table with source URLs and retrieval date, and prints row counts so a build is never silently empty.
- Sources are fetched from the official endpoints (data.gov.hk, department sites, CSDI); nothing is transcribed by hand.
- Where the open-data file lags the printed report (crime 2025), the PDF text layer is parsed and the gap is recorded in the README/notes instead of hidden.
