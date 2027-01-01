#!/usr/bin/env python3
"""Third district batch: count "list" datasets by district (facilities, licences, buildings...)."""
import os, re, sqlite3
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIDY = os.path.join(ROOT, "data", "hk_gov_tidy.sqlite")
RAW = os.path.join(ROOT, "data", "hk_gov_open_data.sqlite")
PERIOD = "2027-01"

# topic, metric, label_en, table, district column, detail column (or None), source
SOURCES = [
    ("markets", "public_markets", "Public markets", "d_fehd_fehdmsms_market_information_4b52", "district_e", None, "FEHD public market information"),
    ("workshops", "vehicle_repair_workshops", "Registered vehicle repair workshops", "d_emsd_emsd1_registered_vehicle_maintenance_wor_94e0", "district_english", None, "EMSD registered vehicle maintenance workshops"),
    ("education", "kindergartens_kes", "Kindergartens joining the Kindergarten Education Scheme", "d_edb_kgjoinkes_kg_join_kes_599d", "district_english", None, "EDB kindergarten scheme list"),
    ("facilities", "outdoor_fitness_equipment", "Outdoor fitness equipment", "d_lcsd_facility_facility_ofe_0866", "district_en", None, "LCSD outdoor fitness equipment"),
    ("governance", "rural_representatives", "Rural representatives", "d_had_json1_list_of_rural_representatives_a211", "district", None, "Home Affairs Dept rural representatives"),
    ("infrastructure", "public_payphones", "Public payphones", "d_ofca_ofca_ofca_dataset_3_de3b", "district", None, "OFCA public payphone register"),
    ("housing", "prh_blocks", "Public rental housing blocks", "d_housing_emms_emms_housing_stock_227f", "district_english_name", None, "HA public rental housing stock"),
]

ALIAS = {"central western": "central and western", "wanchai": "wan chai", "yau tsim": "yau tsim mong", "mong kok": "yau tsim mong"}


def canon(raw):
    k = norm(raw)
    k = re.sub(r" district$", "", k)
    return ALIAS.get(k, k)


def norm(s):
    s = (s or "").lower().replace("&", "and").replace("/", " ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def main():
    t = sqlite3.connect(TIDY)
    r = sqlite3.connect(RAW)
    norms = {norm(en): (i, en) for i, en in t.execute("SELECT id, name_en FROM dim_district")}
    t.execute("DELETE FROM fact WHERE metric IN ('licensed_pharmacies','demolished_buildings')")
    facts = []
    for topic, metric, label, table, dcol, detcol, src in SOURCES:
        agg = Counter()
        miss = Counter()
        for row in r.execute(f'SELECT "{dcol}"' + (f', "{detcol}"' if detcol else "") + f' FROM "{table}"'):
            k = canon(row[0])
            if k not in norms:
                miss[row[0]] += 1
                continue
            agg[(norms[k][0], norms[k][1], row[1] if detcol else None)] += 1
        t.execute("DELETE FROM fact WHERE topic=? AND metric=?", (topic, metric))
        t.execute("INSERT OR REPLACE INTO measures VALUES (?,?,?,?,?)", (topic, metric, label, "", "count"))
        facts.extend((topic, metric, PERIOD, "snapshot", en, did, det, n, "count", "data.gov.hk " + table)
                     for (did, en, det), n in agg.items())
        print(topic, metric, sum(agg.values()), "| unmatched:", list(miss.items())[:5])
    t.executemany("INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,?,?)", facts)
    t.commit()
    print(t.execute("SELECT count(*), count(DISTINCT topic) FROM fact").fetchone())


if __name__ == "__main__":
    main()
