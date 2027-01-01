#!/usr/bin/env python3
"""Build a catalogue of every d_* table: source, title, shape, and whether it looks geo/time-addressable.

Writes table `catalogue` into data/hk_gov_open_data.sqlite and docs/catalogue.csv.
"""
import csv, os, re, sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "hk_gov_open_data.sqlite")
OUT = os.path.join(ROOT, "docs", "catalogue.csv")
GEO = re.compile(r"lat|lon|easting|northing|coord|district|region|區|area", re.I)
TIME = re.compile(r"year|date|month|period|時間|年|月|日期", re.I)


def main():
    con = sqlite3.connect(DB)
    import json
    titles = {p["id"]: p.get("title", "") for p in json.load(open(os.path.join(ROOT, "data", "manifest.json")))}
    meta = {}
    for pkg, title, url in con.execute("SELECT package, title, url FROM harvest_all_log WHERE status='ok'"):
        meta[pkg] = ("csv", title or titles.get(pkg, ""), url)
    for pkg, fmt, url in con.execute("SELECT package, format, url FROM harvest_other_log WHERE status='ok'"):
        meta[pkg] = (fmt.lower(), titles.get(pkg, ""), url)
    import hashlib
    def tname(pid):
        if pid.startswith("hk-"):
            dept, rest = pid[3:].split("-", 1) if "-" in pid[3:] else (pid[3:], "")
        else:
            dept, rest = "other", pid
        rest = re.sub(r"[^a-z0-9]+", "_", rest.lower()).strip("_")[:40]
        return f"d_{dept}_{rest}_{hashlib.md5(pid.encode()).hexdigest()[:4]}"
    t2pkg = {tname(p): p for p in meta}
    con.execute("DROP TABLE IF EXISTS catalogue")
    con.execute("CREATE TABLE catalogue(table_name TEXT PRIMARY KEY, dept TEXT, title TEXT, source TEXT, url TEXT, rows INTEGER, cols INTEGER, columns TEXT, has_geo INTEGER, has_time INTEGER)")
    rows = []
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'd_%' ORDER BY name"):
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{t}")')]
        n = con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0]
        pkg = t2pkg.get(t, "")
        fmt, title, url = meta.get(pkg, ("", "", ""))
        if not title and pkg:
            title = ""
        geo = any(GEO.search(c) for c in cols)
        tim = any(TIME.search(c) for c in cols)
        dept = t.split("_")[1] if t.startswith("d_") else ""
        rows.append((t, dept, title, fmt, url, n, len(cols), ",".join(cols[:60]), int(geo), int(tim)))
    con.executemany("INSERT INTO catalogue VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["table_name", "dept", "title", "source", "url", "rows", "cols", "columns", "has_geo", "has_time"])
        w.writerows(rows)
    print("catalogue", len(rows), "| geo", sum(r[8] for r in rows), "| time", sum(r[9] for r in rows))


if __name__ == "__main__":
    main()
