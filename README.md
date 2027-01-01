# hk-gov-reports

Turning Hong Kong government PDF/CSV reports into tidy, queryable data and small web maps.

First datasets: **Hong Kong Police crime statistics, 2014–2025** (`data/hk_gov_stats.sqlite` + `docs/index.html` POC) and **EPD AQHI air quality, 2013–2026** (`data/hk_epd_air.sqlite`). See [SOURCES.md](SOURCES.md) for the department-by-department inventory of what is built, verified and next.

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
