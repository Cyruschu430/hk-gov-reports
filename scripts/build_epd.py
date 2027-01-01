#!/usr/bin/env python3
"""EPD air quality: hourly AQHI monthly CSVs (2013-12 -> latest) -> station-month summary DB.

Source: data.gov.hk dataset hk-epd-airteam-past-record-of-air-quality-health-index-en
        (https://www.aqhi.gov.hk/epd/ddata/html/history/YYYY/YYYYMM_Eng.csv)
Stations (with coordinates): CSDI dataset epd_rcd_1629267205214_40635
"""
import csv, io, json, os, sqlite3, urllib.request, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "data", "raw", "epd")
DB = os.path.join(ROOT, "data", "hk_epd_air.sqlite")
DGH = "https://data.gov.hk/en-data/api/3/action/package_show?id=hk-epd-airteam-past-record-of-air-quality-health-index-en"
UA = {"User-Agent": "Mozilla/5.0"}


def get(url, timeout=60):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def month_urls():
    pkg = json.loads(get(DGH).decode())
    return sorted(r["url"].replace("http://", "https://") for r in pkg["result"]["resources"]
                  if r["url"].endswith("_Eng.csv"))


def parse_month(text):
    rows = list(csv.reader(io.StringIO(text)))
    hdr_i = next(i for i, r in enumerate(rows) if r and r[0] == "Date")
    stations = rows[hdr_i][2:]
    vals = {s: [] for s in stations}
    for r in rows[hdr_i + 1:]:
        if len(r) < 2 + len(stations):
            continue
        for s, v in zip(stations, r[2:]):
            v = v.strip().rstrip("*")
            if v.isdigit():
                vals[s].append(int(v))
    return vals


def main():
    os.makedirs(RAW, exist_ok=True)
    urls = month_urls()
    print("months", len(urls))
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS aqhi_station_month(station TEXT, year INTEGER, month INTEGER,"
                " mean REAL, p95 REAL, hours_ge7 INTEGER, n INTEGER, PRIMARY KEY(station, year, month))")
    con.execute("DELETE FROM aqhi_station_month")
    for u in urls:
        name = u.rsplit("/", 1)[-1]
        fp = os.path.join(RAW, name)
        if not os.path.exists(fp):
            open(fp, "wb").write(get(u))
        y, m = int(name[:4]), int(name[4:6])
        vals = parse_month(open(fp, encoding="utf-8-sig").read())
        for s, v in vals.items():
            if not v:
                continue
            v2 = sorted(v)
            p95 = v2[min(len(v2) - 1, int(len(v2) * 0.95))]
            con.execute("INSERT OR REPLACE INTO aqhi_station_month VALUES (?,?,?,?,?,?,?)",
                        (s, y, m, round(sum(v) / len(v), 2), p95, sum(1 for x in v if x >= 7), len(v)))
    # station coordinates from CSDI
    sx = json.loads(get("https://portal.csdi.gov.hk/csdi-webpage/file-api?dataset_id=epd_rcd_1629267205214_40635&format=geojson").decode())
    con.execute("CREATE TABLE IF NOT EXISTS station(name TEXT PRIMARY KEY, lat REAL, lon REAL)")
    con.execute("DELETE FROM station")
    for f in sx.get("features", []):
        p = f["properties"]; g = f["geometry"]["coordinates"]
        nm = next((p[k] for k in p if "NAME" in k.upper() and isinstance(p[k], str)), None) or str(p)[:40]
        con.execute("INSERT OR REPLACE INTO station VALUES (?,?,?)", (nm, g[1], g[0]))
    con.commit()
    print("rows", con.execute("select count(*), min(year), max(year) from aqhi_station_month").fetchone())
    print("stations", con.execute("select count(*) from station").fetchone())
    con.close()


if __name__ == "__main__":
    main()
