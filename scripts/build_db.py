#!/usr/bin/env python3
"""Build the Hong Kong Police crime statistics database (SQLite + JSON for the POC page).

Sources (all public, downloaded into data/raw/):
  - crime_details.csv                 HKPF, annual 2014-2024 by crime type (Big5)
  - crime_details_overall.csv         HKPF, monthly 2022-2024 overall & violent
  - crime_situation_comparison_en.csv HKPF, 2023 vs 2024 comparison
  - hkpr2025_app08.txt                pdftotext -layout of appendix 8, Hong Kong Police
                                      Review 2025 (text layer, 2024 & 2025 by region)
  - hkpr2024_app08.txt                pdftotext -layout of appendix 8, Hong Kong Police
                                      Review 2024 (2023 & 2024 by region)
"""
import csv, json, os, re, sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "data", "raw")
DB = os.path.join(ROOT, "data", "hk_gov_stats.sqlite")
DOCS = os.path.join(ROOT, "docs")

# 2025 headline figures quoted in the Hong Kong Police Review 2025 text (p. "二零二五年" summary).
# The open-data CSV has not been extended to 2025 yet (checked 2026-12-31, CSV ends 2024).
PDF_2025 = {"overall": 89137, "violent": 8823, "deception": 43212, "detection_rate": 30.3, "crime_rate": 1184}
# 2025 murder figure includes 168 deaths from the Wang Fuk Court fire (footnote # in the review).
PDF_2025_FOOTNOTE = {"murder_manslaughter": "includes 168 deaths from the Tai Po Wang Fuk Court fire"}

ANNUAL_COLS = ["year", "overall", "crime_rate", "violent", "violent_rate", "homicide", "robbery",
               "burglary", "wounding", "drug", "intimidation", "rape", "theft", "pickpocket",
               "vehicle_theft", "deception", "triad", "juveniles", "young_persons", "youth"]


def read_big5(path):
    for enc in ("big5hkscs", "big5", "cp950"):
        try:
            return open(path, encoding=enc).read()
        except UnicodeDecodeError:
            continue
    return open(path, encoding="utf-8", errors="replace").read()


def parse_annual():
    rows = list(csv.reader(read_big5(os.path.join(RAW, "crime_details.csv")).splitlines()))
    out = []
    for r in rows[1:]:
        if not r or not r[0].strip().isdigit():
            continue
        out.append([int(x.replace(",", "").strip()) if x.strip() else None for x in r[:20]])
    return out


def parse_monthly():
    rows = list(csv.DictReader(open(os.path.join(RAW, "crime_details_overall.csv"), encoding="utf-8-sig")))
    out = []
    for r in rows:
        k = {kk.strip(): (vv or "").strip() for kk, vv in r.items() if kk}
        out.append((int(k["Year"]), k["Month"], int(k["Overall"]), int(k["Violent"])))
    return out


TOK = re.compile(r'(?<![\w,])-?\d[\d,]*(?:\.\d+)?')


def parse_region_file(path):
    """Return (categories, region_totals, total) from one appendix 8 text layer."""
    t = open(path, encoding="utf-8").read()
    cats = {}
    for line in t.split("\n"):
        m = re.match(r"\s*(\d{1,2})\.?\s+(\S.*)$", line)
        if not m:
            continue
        rest = m.group(2)
        nums = [n.replace(",", "") for n in TOK.findall(rest)]
        ints = [int(n) for n in nums if "." not in n]
        if len(ints) < 3:  # numbers wrapped onto the next line: skip rather than guess
            continue
        name = re.split(r"\s{2,}", rest)[0].strip()[:70]
        cats.setdefault(int(m.group(1)), {"name": name, "prev": ints[-3], "curr": ints[-2]})
    regions = None
    total = None
    for line in t.split("\n"):
        if "GRAND TOTAL" in line.upper():
            vals = [float(n.replace(",", "")) for n in TOK.findall(line.split("TOTAL", 1)[-1])]
            nums = [int(v) for v in vals if v == int(v)]
            if len(nums) >= 14:
                regions = nums[:12]
                total = nums[12:14]
    return cats, regions, total


REGION_CODES = ["HKI", "KE", "KW", "NTN", "NTS", "MARINE"]


def main():
    annual = parse_annual()
    monthly = parse_monthly()
    cat25, reg25, tot25 = parse_region_file(os.path.join(RAW, "hkpr2025_app08.txt"))
    cat24, reg24, tot24 = parse_region_file(os.path.join(RAW, "hkpr2024_app08.txt"))

    if os.path.exists(DB):
        os.remove(DB)
    con = sqlite3.connect(DB)
    c = con.cursor()
    c.execute("CREATE TABLE annual_year(" + ",".join(f"{k} INTEGER" for k in ANNUAL_COLS) + ")")
    c.executemany("INSERT INTO annual_year VALUES (" + ",".join("?" * len(ANNUAL_COLS)) + ")", annual)
    c.execute("CREATE TABLE monthly(year INTEGER, month TEXT, overall INTEGER, violent INTEGER)")
    c.executemany("INSERT INTO monthly VALUES (?,?,?,?)", monthly)
    c.execute("CREATE TABLE region_total(region TEXT, year INTEGER, count INTEGER, PRIMARY KEY(region, year))")
    for y, regs in ((2024, reg25 if tot25 else None), (2025, reg25)):
        if regs:
            for code, n in zip(REGION_CODES, regs[0::2] if y == 2024 else regs[1::2]):
                c.execute("INSERT INTO region_total VALUES (?,?,?)", (code, y, n))
    # 2023 from the 2024 review appendix (prev column of each region pair)
    if reg24:
        for code, n in zip(REGION_CODES, reg24[0::2]):
            c.execute("INSERT INTO region_total VALUES (?,?,?)", (code, 2023, n))
    c.execute("CREATE TABLE category(year INTEGER, category_id INTEGER, name TEXT, count INTEGER, note TEXT)")
    for y, cats in ((2024, cat24), (2025, cat25)):
        for cid, v in cats.items():
            note = PDF_2025_FOOTNOTE.get("murder_manslaughter") if cid == 3 and y == 2025 else None
            c.execute("INSERT INTO category VALUES (?,?,?,?,?)", (y, cid, v["name"], v["curr"], note))
    c.execute("CREATE TABLE meta(key TEXT, value TEXT)")
    for k, v in PDF_2025.items():
        c.execute("INSERT INTO meta VALUES (?,?)", (k, str(v)))
    con.commit()
    con.close()

    # JSON for the self-contained page
    annual_out = [dict(zip(ANNUAL_COLS, r)) for r in annual]
    annual_out.append({"year": 2025, "overall": PDF_2025["overall"], "violent": PDF_2025["violent"],
                       "deception": PDF_2025["deception"], "crime_rate": PDF_2025["crime_rate"]})
    region = {}
    for code, y, n in con_rows(DB, "SELECT region, year, count FROM region_total"):
        region.setdefault(str(y), {})[code] = n
    cats = {"2024": cat24, "2025": cat25}
    payload = {"annual": annual_out, "monthly": monthly, "region": region,
               "categories": cats, "meta": PDF_2025}
    os.makedirs(DOCS, exist_ok=True)
    with open(os.path.join(DOCS, "data.json"), "w") as f:
        json.dump(payload, f, ensure_ascii=False)
    tpl = open(os.path.join(DOCS, "index.template.html"), encoding="utf-8").read()
    with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8") as f:
        f.write(tpl.replace("/*__DATA__*/null", json.dumps(payload, ensure_ascii=False)))
    print("annual years", [r["year"] for r in annual_out])
    print("monthly rows", len(monthly), "| categories parsed", len(cat24), len(cat25),
          "| region years", sorted(region))
    print("DB", DB, os.path.getsize(DB), "bytes")


def con_rows(db, sql):
    con = sqlite3.connect(db)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


if __name__ == "__main__":
    main()
