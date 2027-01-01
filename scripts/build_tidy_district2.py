#!/usr/bin/env python3
"""Second district batch: poverty (C&SD, 2009-2020), hawker licences (FEHD), building records (BD)."""
import os, re, sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIDY = os.path.join(ROOT, "data", "hk_gov_tidy.sqlite")
RAW = os.path.join(ROOT, "data", "hk_gov_open_data.sqlite")


def norm(s):
    s = (s or "").lower().replace("&", "and").replace("/", " ")
    s = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()
    return s


ALIAS = {"central western": "central and western", "wanchai": "wan chai"}


def dst(norms, raw):
    k = ALIAS.get(norm(raw), norm(raw))
    return norms.get(k)


def main():
    t = sqlite3.connect(TIDY)
    r = sqlite3.connect(RAW)
    norms = {norm(en): (i, en) for i, en in t.execute("SELECT id, name_en FROM dim_district")}
    facts = []
    metrics = [
        ("poverty", "poverty_persons", "Persons in poverty (detail = policy scenario)", "貧窮人口", "thousand persons"),
        ("poverty", "poverty_rate_pct", "Poverty rate % (detail = policy scenario)", "貧窮率", "percent"),
        ("poverty", "population", "Population", "人口", "thousand persons"),
        ("hawker", "hawker_licences", "Hawker licences (detail = licence type)", "小販牌照", "count"),
        ("building", "buildings_recorded", "Buildings on record (detail = building type)", "樓宇記錄", "count"),
    ]

    # --- poverty: overall rows only (all other dimensions "Not applicable")
    pt = "d_censtatd_tablechart_b9xx0005_cdf6"
    cols = [x[1] for x in r.execute(f'PRAGMA table_info("{pt}")')]
    dims = [c for c in cols[2:23] if c != "district_council_district"]
    where = " AND ".join(f'"{c}"=\'Not applicable\'' for c in dims)
    vals = {}
    for year, cat, dist, v in r.execute(f'SELECT year, poverty_category, district_council_district, number_of_persons_000 FROM "{pt}" WHERE {where}'):
        d = dst(norms, re.sub(r"^\d+\s*-\s*", "", dist or ""))
        if not d or v in (None, ""):
            continue
        val = float(v)
        if cat == "Not applicable":
            facts.append(("poverty", "population", str(year), "year", d[1], d[0], None, val, "thousand persons", "C&SD Hong Kong Poverty Situation Report"))
        else:
            facts.append(("poverty", "poverty_persons", str(year), "year", d[1], d[0], cat, val, "thousand persons", "C&SD Hong Kong Poverty Situation Report"))
        vals.setdefault((str(year), d[0], d[1]), {})[cat] = val
    for (yr, did, en), m in vals.items():
        pop = m.get("Not applicable")
        if not pop:
            continue
        for cat, v in m.items():
            if cat != "Not applicable":
                facts.append(("poverty", "poverty_rate_pct", yr, "year", en, did, cat, round(v / pop * 100, 1), "percent", "C&SD Hong Kong Poverty Situation Report (derived)"))

    # --- hawker licences
    for dname, ltype in r.execute('SELECT district_e, licence_type_e FROM "d_fehd_fehdhlcs_hawker_information_db15"'):
        d = dst(norms, dname)
        if d:
            facts.append(("hawker", "hawker_licences", "2027-01", "snapshot", d[1], d[0], ltype, 1, "count", "FEHD hawker licence information"))

    # --- building records by district and decade of the recorded date
    for dist, dt, btype in r.execute('SELECT search1_e, nsearch3_e, nsearch5_e FROM "d_bd_opendata_building_information_75ea"'):
        d = dst(norms, dist)
        m = re.match(r"(\d{4})", dt or "")
        if not d or not m:
            continue
        decade = f"{(int(m.group(1)) // 10) * 10}s"
        facts.append(("building", "buildings_recorded", decade, "decade", d[1], d[0], btype or None, 1, "count", "BD building information and age records"))

    # aggregate count facts (rows added with value 1 for hawker / buildings)
    from collections import Counter
    agg = Counter()
    out2 = []
    for row in facts:
        if row[1] in ("hawker_licences", "buildings_recorded"):
            agg[row[:7] + row[8:]] += 1
        else:
            out2.append(row)
    for k, n in agg.items():
        out2.append((k[0], k[1], k[2], k[3], k[4], k[5], k[6], n, k[7], k[8]))
    for topic in ("poverty", "hawker", "building"):
        t.execute("DELETE FROM fact WHERE topic=?", (topic,))
    for m in metrics:
        t.execute("INSERT OR REPLACE INTO measures VALUES (?,?,?,?,?)", m)
    t.executemany("INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,?,?)", out2)
    t.commit()
    print(t.execute("SELECT topic, count(*) FROM fact GROUP BY 1").fetchall())
    print(t.execute("SELECT count(*) FROM fact").fetchone())
    print(t.execute("SELECT * FROM fact WHERE topic='poverty' AND metric='poverty_rate_pct' AND period='2019' ORDER BY value DESC LIMIT 3").fetchall())


if __name__ == "__main__":
    main()
