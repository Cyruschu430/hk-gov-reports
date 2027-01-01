#!/usr/bin/env python3
"""Build data/hk_gov_tidy.sqlite: one long fact table across the curated departments.

fact(topic, metric, period, period_type, area, district_id, detail, value, unit, source)
measures(topic, metric, label_en, label_tc, unit)

Only joins to dim_district where the source is actually district-level (none in this batch yet).
"""
import os, re, sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "hk_gov_reports.sqlite")
DB = os.path.join(ROOT, "data", "hk_gov_tidy.sqlite")

REGION = {"HKI": "Hong Kong Island", "KE": "Kowloon East", "KW": "Kowloon West",
          "NTN": "New Territories North", "NTS": "New Territories South", "MARINE": "Marine"}
RVD_AREA = {"Hong Kong": "Hong Kong Island", "Kowloon": "Kowloon", "New Territories": "New Territories"}
CLASS = {f"Class {c}": c for c in "ABCDE"}
MON = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}

MEASURES = [
    ("crime", "crime_reported", "Reported crimes", "舉報罪案", "count"),
    ("crime", "violent_crime", "Violent crimes", "暴力罪案", "count"),
    ("crime", "crime_rate", "Crime rate per 100 000 population", "每十萬人罪案率", "per 100000"),
    ("crime", "violent_rate", "Violent crime rate per 100 000 population", "每十萬人暴力罪案率", "per 100000"),
    ("crime", "crime_by_type", "Reported crimes by offence (type in detail)", "按罪行分類的舉報罪案", "count"),
    ("property", "rent_hkd_m2", "Average monthly rent, private domestic (HKD/m²)", "私人住宅平均月租（每平方米）", "HKD per m2 per month"),
    ("property", "price_hkd_m2", "Average price, private domestic (HKD/m²)", "私人住宅平均售價（每平方米）", "HKD per m2"),
    ("fire", "fires", "Fires by classification (type in detail)", "按分類的火警", "count"),
    ("water", "fresh_water_total", "Total fresh water supply", "食水總供應量", "million m3"),
    ("water", "dongjiang_water", "Dongjiang water supplied", "東江水供應", "million m3"),
    ("water", "local_yield", "Fresh water from local yield", "本地水源", "million m3"),
    ("integrity", "icac_new_cases", "ICAC new cases", "廉署新個案", "count"),
    ("integrity", "icac_completed", "ICAC cases completed in year", "廉署年內完成個案", "count"),
]


def main():
    if os.path.exists(DB):
        os.remove(DB)
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE dim_district(id TEXT PRIMARY KEY, name_en TEXT, name_tc TEXT, name_sc TEXT, region TEXT)")
    rows = [("D01", "Central and Western", "中西區", "中西区", "HK"), ("D02", "Wan Chai", "灣仔區", "湾仔区", "HK"),
            ("D03", "Eastern", "東區", "东区", "HK"), ("D04", "Southern", "南區", "南区", "HK"),
            ("D05", "Yau Tsim Mong", "油尖旺區", "油尖旺区", "KLN"), ("D06", "Sham Shui Po", "深水埗區", "深水埗区", "KLN"),
            ("D07", "Kowloon City", "九龍城區", "九龙城区", "KLN"), ("D08", "Wong Tai Sin", "黃大仙區", "黄大仙区", "KLN"),
            ("D09", "Kwun Tong", "觀塘區", "观塘区", "KLN"), ("D10", "Kwai Tsing", "葵青區", "葵青区", "NT"),
            ("D11", "Tsuen Wan", "荃灣區", "荃湾区", "NT"), ("D12", "Tuen Mun", "屯門區", "屯门区", "NT"),
            ("D13", "Yuen Long", "元朗區", "元朗区", "NT"), ("D14", "North", "北區", "北区", "NT"),
            ("D15", "Tai Po", "大埔區", "大埔区", "NT"), ("D16", "Sha Tin", "沙田區", "沙田区", "NT"),
            ("D17", "Sai Kung", "西貢區", "西贡区", "NT"), ("D18", "Islands", "離島區", "离岛区", "NT")]
    c.executemany("INSERT INTO dim_district VALUES (?,?,?,?,?)", rows)
    c.execute("CREATE TABLE fact(topic TEXT, metric TEXT, period TEXT, period_type TEXT, area TEXT, district_id TEXT, detail TEXT, value REAL, unit TEXT, source TEXT)")
    c.execute("CREATE TABLE measures(topic TEXT, metric TEXT, label_en TEXT, label_tc TEXT, unit TEXT, PRIMARY KEY(topic, metric))")
    c.executemany("INSERT INTO measures VALUES (?,?,?,?,?)", MEASURES)

    s = sqlite3.connect(SRC)
    out = []

    def add(topic, metric, period, ptype, area, detail, value, source):
        unit = next((m[4] for m in MEASURES if m[1] == metric), "count")
        out.append((topic, metric, str(period), ptype, area, None, detail, value, unit, source))

    # --- police: annual by crime type (2014-2024)
    cols = [r[1] for r in s.execute("PRAGMA table_info(police_annual_year)")][1:]
    for yr, *vals in s.execute("SELECT * FROM police_annual_year"):
        for col, v in zip(cols, vals):
            if v is None:
                continue
            metric = {"overall": "crime_reported", "violent": "violent_crime", "crime_rate": "crime_rate",
                      "violent_rate": "violent_rate"}.get(col, "crime_by_type")
            detail = None if metric in ("crime_reported", "violent_crime", "crime_rate", "violent_rate") else col
            add("crime", metric, yr, "year", "Hong Kong", detail, v, "Hong Kong Police Review / Police in Figures")
    # 2025 headline from the Review (only three figures parsed)
    for k, metric in (("overall", "crime_reported"), ("violent", "violent_crime"), ("deception", "crime_by_type")):
        v = s.execute("SELECT value FROM police_meta WHERE key=?", (k,)).fetchone()
        if v:
            add("crime", metric, 2025, "year", "Hong Kong", "deception" if k == "deception" else None, float(v[0]), "Hong Kong Police Review 2025")
    # regions
    for region, yr, n in s.execute("SELECT region, year, count FROM police_region_total"):
        add("crime", "crime_reported", yr, "year", REGION.get(region, region), None, n, "Hong Kong Police Review appendix 8")
    # monthly
    for yr, mon, overall, violent in s.execute("SELECT year, month, overall, violent FROM police_monthly"):
        p = "%d-%02d" % (yr, MON[mon])
        add("crime", "crime_reported", p, "month", "Hong Kong", None, overall, "Police in Figures (monthly)")
        add("crime", "violent_crime", p, "month", "Hong Kong", None, violent, "Police in Figures (monthly)")
    # by category
    for yr, name, n in s.execute("SELECT year, name, count FROM police_category"):
        add("crime", "crime_by_type", yr, "year", "Hong Kong", name.strip(), n, "Hong Kong Police Review appendix 9")

    # --- RVD rents and prices
    for table, metric in (("rvd_rent_monthly", "rent_hkd_m2"), ("rvd_price_monthly", "price_hkd_m2")):
        for ym, seg, val in s.execute(f"SELECT ym, segment, value FROM {table}"):
            if val is None:
                continue
            m = re.match(r"(Class [A-E]) (.+)", seg)
            cls, area = (m.group(1), m.group(2)) if m else ("", seg)
            add("property", metric, ym, "month", RVD_AREA.get(area, area), CLASS.get(cls, cls), val,
                "Rating and Valuation Department, property market statistics")

    # --- FSD
    for ym, cls, n in s.execute("SELECT ym, classification, count FROM fsd_fire_monthly"):
        add("fire", "fires", ym, "month", "Hong Kong", cls, n, "Fire Services Department, classification of fires")

    # --- WSD
    for yr, dj, local, total in s.execute("SELECT year, dongjiang_m3m, local_yield_m3m, total_m3m FROM wsd_water_annual"):
        add("water", "fresh_water_total", yr, "year", "Hong Kong", None, total, "Water Supplies Department, annual fresh water supply")
        add("water", "dongjiang_water", yr, "year", "Hong Kong", None, dj, "Water Supplies Department, annual fresh water supply")
        add("water", "local_yield", yr, "year", "Hong Kong", None, local, "Water Supplies Department, annual fresh water supply")

    # --- ICAC
    for yr, new, comp, brought, comp_b in s.execute("SELECT * FROM icac_caseload"):
        add("integrity", "icac_new_cases", yr, "year", "Hong Kong", None, new, "ICAC annual caseload")
        add("integrity", "icac_completed", yr, "year", "Hong Kong", None, comp, "ICAC annual caseload")

    c.executemany("INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,?,?)", out)
    c.commit()
    print(c.execute("SELECT count(*) FROM fact").fetchone()[0], "fact rows")
    print(c.execute("SELECT topic, count(*) FROM fact GROUP BY 1").fetchall())
    print(c.execute("SELECT count(*) FROM measures").fetchone()[0], "measures")
    c.close()


if __name__ == "__main__":
    main()
