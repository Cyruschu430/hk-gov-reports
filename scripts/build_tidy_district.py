#!/usr/bin/env python3
"""Append district-level snapshot facts (schools, LCSD venues, light public housing units, metered parking)
to data/hk_gov_tidy.sqlite, joined to dim_district.

Idempotent: removes the topics it owns before inserting. Reads the harvested tables in hk_gov_open_data.sqlite.
"""
import os, re, sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIDY = os.path.join(ROOT, "data", "hk_gov_tidy.sqlite")
RAW = os.path.join(ROOT, "data", "hk_gov_open_data.sqlite")
PERIOD = "2027-01"

TABLES = {
    "schools": ("d_edb_schinfo_school_location_and_information_7a6e", "district", "english_category", "schools", "Schools by type (EDB)"),
    "lcsd_venues": ("d_lcsd_venue_venue_bcc3", "district_en", "category_en", "lcsd_venues", "LCSD venues by category"),
    "lph_units": ("d_hb_lph_housing_stock_b096", "district_english_name", None, "lph_units", "Light public housing units"),
    "metered_parking": ("d_td_msd_1_metered_parking_spaces_data_67dc", "district", "vehicletype", "metered_parking_spaces", "Metered parking spaces by vehicle type"),
}


ALIAS = {"wanchai": "wan chai"}


def norm(s):
    s = (s or "").lower().replace("&", "and")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def main():
    t = sqlite3.connect(TIDY)
    r = sqlite3.connect(RAW)
    names = {norm(en): (i, en) for i, en in t.execute("SELECT id, name_en FROM dim_district")}
    # aliases: LCSD uses "Central & Western" -> "central and western" (same), "Wong Tai Sin", "Tsuen Wan" ...
    for topic, (table, dcol, d2col, metric, label) in TABLES.items():
        t.execute("DELETE FROM fact WHERE topic=?", (topic,))
        t.execute("INSERT OR REPLACE INTO measures VALUES (?,?,?,?,?)", (topic, metric, label, "", "count"))
        q = f'SELECT "{dcol}"' + (f', "{d2col}"' if d2col else "") + f' FROM "{table}"'
        agg = {}
        unmatched = {}
        for row in r.execute(q):
            d = norm(row[0])
            d = ALIAS.get(d, d)
            if d not in names:
                unmatched[row[0]] = unmatched.get(row[0], 0) + 1
                continue
            key = (names[d][0], names[d][1], row[1] if d2col else None)
            agg[key] = agg.get(key, 0) + 1
        t.executemany("INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,?,?)",
                      [(topic, metric, PERIOD, "snapshot", en, did, det, n, "count", "data.gov.hk " + table) for (did, en, det), n in agg.items()])
        print(topic, sum(agg.values()), "rows | unmatched:", list(unmatched.items())[:6])
    t.commit()
    print(t.execute("SELECT topic, count(*) FROM fact GROUP BY 1").fetchall())
    t.close()


if __name__ == "__main__":
    main()
