#!/usr/bin/env python3
"""Build data/hk_gov_reports.sqlite — one consolidated DB across departments.

Adds (all non-geographic tables; feeds a later GIS layer):
  rvd_rent_monthly   RVD private domestic average rents, Class A/B/C x HK/Kowloon/NT, monthly (1999-01 ->)
  rvd_price_monthly  RVD private domestic average prices, same shape
  fsd_fire_monthly   FSD fire classification counts, monthly (2019-01 ->)
  wsd_water_annual   WSD fresh water supply, annual (2014 ->)
  icac_caseload      ICAC annual caseload
Plus copies of the police tables (from hk_gov_stats.sqlite) and EPD tables (from hk_epd_air.sqlite).

Every source is recorded in the `sources` table with url and retrieval date.
"""
import csv, io, json, os, re, sqlite3, urllib.request, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "data", "raw")
DB = os.path.join(ROOT, "data", "hk_gov_reports.sqlite")
UA = {"User-Agent": "Mozilla/5.0"}
TODAY = datetime.date.today().isoformat()


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read()


def read_csv(url, enc="utf-8-sig"):
    fp = os.path.join(RAW, "depts", url.rsplit("/", 1)[-1])
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    if not os.path.exists(fp):
        open(fp, "wb").write(get(url))
    return list(csv.reader(io.StringIO(open(fp, "rb").read().decode(enc, "replace"))))


def mm(y, m):
    return f"{y:04d}-{m:02d}"


def build_rvd(con, url, table):
    rows = read_csv(url)
    hdr = rows[1]
    cols = [(i, hdr[i].strip()) for i in range(1, len(hdr)) if hdr[i].strip() and not hdr[i].strip().endswith("Remarks")]
    con.executemany(f"INSERT OR REPLACE INTO {table}(ym, segment, value, remark) VALUES (?,?,?,?)", _rvd_rows(rows[2:], cols, hdr))
    return len(rows) - 2


def _rvd_rows(data, cols, hdr):
    out = []
    for r in data:
        if not r or not re.match(r"^\d{2}-\d{4}$", r[0].strip()):
            continue
        m, y = r[0].split("-")
        ym = mm(int(y), int(m))
        for i, name in cols:
            v = r[i].strip() if i < len(r) else ""
            val = float(v.replace(",", "")) if re.match(r"^-?[\d,.]+$", v) else None
            rem = r[i + 1].strip() if i + 1 < len(r) else ""
            out.append((ym, name, val, rem or None))
    return out


def build_fsd(con, url):
    rows = read_csv(url, "utf-8")
    hdr = rows[0]
    cls = ["Electricity and others" if "Electric" in h else re.sub(r"[^\x20-\x7E]+", " ", h).strip() for h in hdr[1:]]
    n = 0
    for r in rows[1:]:
        if not r or "-" not in r[0]:
            continue
        mon, yy = r[0].split("-")
        try:
            ym = mm(2000 + int(yy), datetime.datetime.strptime(mon, "%b").month)
        except ValueError:
            continue
        for c, v in zip(cls, r[1:]):
            if v.strip().replace(",", "").isdigit():
                con.execute("INSERT OR REPLACE INTO fsd_fire_monthly VALUES (?,?,?)", (ym, c, int(v.replace(",", ""))))
        n += 1
    return n


def build_wsd(con, url):
    rows = read_csv(url)
    hdr = [h.strip() for h in rows[0]]
    n = 0
    for r in rows[1:]:
        if r and r[0].strip().isdigit():
            con.execute("INSERT OR REPLACE INTO wsd_water_annual VALUES (?,?,?,?)",
                        (int(r[0]), int(r[1]), int(r[2]), int(r[3])))
            n += 1
    return n, hdr


def build_icac(con, url):
    rows = read_csv(url)
    n = 0
    for r in rows[1:]:
        if r and r[0].strip().isdigit():
            con.execute("INSERT OR REPLACE INTO icac_caseload VALUES (?,?,?,?,?)", tuple(int(x) for x in r[:5]))
            n += 1
    return n


def copy_from(src_db, tables_prefix):
    if not os.path.exists(src_db):
        return
    con = sqlite3.connect(DB)
    con.execute("ATTACH DATABASE ? AS src", (src_db,))
    for (name,) in con.execute("SELECT name FROM src.sqlite_master WHERE type='table'"):
        new = tables_prefix + name
        con.execute(f"DROP TABLE IF EXISTS {new}")
        con.execute(f"CREATE TABLE {new} AS SELECT * FROM src.{name}")
    con.commit()
    con.execute("DETACH DATABASE src")
    con.close()


def main():
    if os.path.exists(DB):
        os.remove(DB)
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE sources(dept TEXT, dataset TEXT, url TEXT, retrieved TEXT, rows INTEGER)")
    con.execute("CREATE TABLE rvd_rent_monthly(ym TEXT, segment TEXT, value REAL, remark TEXT, PRIMARY KEY(ym, segment))")
    con.execute("CREATE TABLE rvd_price_monthly(ym TEXT, segment TEXT, value REAL, remark TEXT, PRIMARY KEY(ym, segment))")
    con.execute("CREATE TABLE fsd_fire_monthly(ym TEXT, classification TEXT, count INTEGER, PRIMARY KEY(ym, classification))")
    con.execute("CREATE TABLE wsd_water_annual(year INTEGER PRIMARY KEY, dongjiang_m3m INTEGER, local_yield_m3m INTEGER, total_m3m INTEGER)")
    con.execute("CREATE TABLE icac_caseload(year INTEGER PRIMARY KEY, new_cases INTEGER, completed_in_year INTEGER, brought_forward INTEGER, completed_from_brought_forward INTEGER)")

    u1 = "https://www.rvd.gov.hk/datagovhk/1.1M.csv"
    u2 = "https://www.rvd.gov.hk/datagovhk/1.2M.csv"
    u3 = "https://www.hkfsd.gov.hk/datagovhk/datasets/Classification_of_Fires_eng.csv"
    u4 = "https://www.wsd.gov.hk/datagovhk/en-data/annual_quantity_of_fresh_water_supply_en.csv"
    u5 = "https://www.icac.org.hk/datagovhk/opendata/ops/stats/04_caseload_en.csv"
    con.execute("INSERT INTO sources VALUES ('HKPF','crime 2014-2025 + region 2023-2025','data.gov.hk hk-hkpf-* + Police Review 2025 appendix','2026-12-31',0)")
    con.execute("INSERT INTO sources VALUES ('EPD','AQHI station-month 2013-2026','data.gov.hk hk-epd-airteam-*',? ,0)", (TODAY,))
    build_rvd(con, u1, "rvd_rent_monthly")
    build_rvd(con, u2, "rvd_price_monthly")
    con.execute("INSERT INTO sources VALUES ('RVD','private domestic rents & prices, class A/B/C, HK/KLNT/NT, monthly',?,?,0)", (u1 + " ; " + u2, TODAY))
    n = build_fsd(con, u3)
    con.execute("INSERT INTO sources VALUES ('FSD','fires by classification, monthly',?,?,?)", (u3, TODAY, n))
    n, _ = build_wsd(con, u4)
    con.execute("INSERT INTO sources VALUES ('WSD','fresh water supply, annual',?,?,?)", (u4, TODAY, n))
    n = build_icac(con, u5)
    con.execute("INSERT INTO sources VALUES ('ICAC','annual caseload',?,?,?)", (u5, TODAY, n))
    con.commit()
    con.close()

    copy_from(os.path.join(ROOT, "data", "hk_gov_stats.sqlite"), "police_")
    copy_from(os.path.join(ROOT, "data", "hk_epd_air.sqlite"), "epd_")

    con = sqlite3.connect(DB)
    con.execute("UPDATE sources SET rows=(SELECT count(*) FROM police_annual_year)+(SELECT count(*) FROM police_monthly)+(SELECT count(*) FROM police_region_total)+(SELECT count(*) FROM police_category) WHERE dept='HKPF'")
    con.execute("UPDATE sources SET rows=(SELECT count(*) FROM epd_aqhi_station_month) WHERE dept='EPD'")
    con.execute("UPDATE sources SET rows=(SELECT count(*) FROM rvd_rent_monthly)+(SELECT count(*) FROM rvd_price_monthly) WHERE dept='RVD'")
    con.execute("UPDATE sources SET rows=(SELECT count(*) FROM fsd_fire_monthly) WHERE dept='FSD'")
    con.execute("UPDATE sources SET rows=(SELECT count(*) FROM wsd_water_annual) WHERE dept='WSD'")
    con.execute("UPDATE sources SET rows=(SELECT count(*) FROM icac_caseload) WHERE dept='ICAC'")
    con.commit()
    for t in ("rvd_rent_monthly", "rvd_price_monthly", "fsd_fire_monthly", "wsd_water_annual", "icac_caseload",
              "police_annual_year", "epd_aqhi_station_month", "epd_station"):
        try:
            n, lo, hi = con.execute(f"SELECT count(*), min(rowid), max(rowid) FROM {t}").fetchone()
            print(f"{t:24s} {n:6d} rows")
        except Exception as e:
            print(t, "ERR", e)
    con.close()
    print("DB", DB, os.path.getsize(DB))


if __name__ == "__main__":
    main()
