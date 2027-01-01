#!/usr/bin/env python3
"""Harvest every data.gov.hk package that offers an English CSV into data/hk_gov_open_data.sqlite.

Reads data/manifest.json (from harvest_manifest.py) and loads the first English CSV of each
package as table `d_<dept>_<slug>` (all TEXT columns). Logs to harvest_all_log.
Concurrency only for downloads; SQLite writes happen on the main thread.
"""
import csv, io, json, os, re, sqlite3, sys, urllib.request, datetime, concurrent.futures as cf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAN = os.path.join(ROOT, "data", "manifest.json")
DB = os.path.join(ROOT, "data", "hk_gov_open_data.sqlite")
UA = {"User-Agent": "Mozilla/5.0"}
TODAY = datetime.date.today().isoformat()
MAX_BYTES = 20_000_000
SKIP_UNLESS = None


def fetch(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60)
        raw = r.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return None, "too-big"
        return raw, "ok"
    except Exception as e:
        return None, str(e)[:70]


def decode(raw):
    for enc in ("utf-8-sig", "big5hkscs", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def load_text(con, table, text):
    try:
        rows = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error:
        rows = [ln.split(",") for ln in text.splitlines()]
    rows = [r for r in rows if any(c.strip() for c in r)]
    if len(rows) < 2:
        return 0
    width = max(len(r) for r in rows[:50])
    hdr = rows[0]
    cols = []
    for i in range(width):
        c = re.sub(r"\W+", "_", (hdr[i] if i < len(hdr) else "").strip()).strip("_").lower()[:40] or f"c{i}"
        cols.append(c if c not in cols else f"{c}_{i}")
    con.execute(f'DROP TABLE IF EXISTS "{table}"')
    con.execute(f'CREATE TABLE "{table}"(' + ",".join(f'"{c}" TEXT' for c in cols) + ")")
    con.executemany(f'INSERT INTO "{table}" VALUES (' + ",".join("?" * width) + ")",
                    [(r + [""] * (width - len(r)))[:width] for r in rows[1:]])
    return len(rows) - 1


def tname(pid):
    if pid.startswith("hk-"):
        dept, rest = pid[3:].split("-", 1) if "-" in pid[3:] else (pid[3:], "")
    else:
        dept, rest = "other", pid
    rest = re.sub(r"[^a-z0-9]+", "_", rest.lower()).strip("_")[:46]
    return f"d_{dept}_{rest}"


def main():
    man = json.load(open(MAN))
    todo = [p for p in man if p.get("csv_en")]
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS harvest_all_log(dept TEXT, package TEXT, title TEXT, url TEXT, rows INTEGER, status TEXT, retrieved TEXT)")
    have = {r[0] for r in con.execute("SELECT package FROM harvest_all_log WHERE status='ok'")}
    todo = [p for p in todo if p["id"] not in have]
    print("to fetch", len(todo), flush=True)
    pq = cf.ThreadPoolExecutor(max_workers=6)
    futs = {pq.submit(fetch, p["csv_en"][0]): p for p in todo}
    n = 0
    for fut in cf.as_completed(futs):
        p = futs[fut]
        raw, why = fut.result()
        dept = p["id"][3:].split("-")[0] if p["id"].startswith("hk-") else "other"
        if raw is None:
            con.execute("INSERT INTO harvest_all_log VALUES (?,?,?,?,?,?,?)", (dept, p["id"], p["title"], p["csv_en"][0], 0, "fail " + why, TODAY))
            continue
        text = decode(raw)
        if text is None:
            con.execute("INSERT INTO harvest_all_log VALUES (?,?,?,?,?,?,?)", (dept, p["id"], p["title"], p["csv_en"][0], 0, "fail decode", TODAY))
            continue
        table = tname(p["id"])
        try:
            rows = load_text(con, table, text)
        except Exception as e:
            con.execute("INSERT INTO harvest_all_log VALUES (?,?,?,?,?,?,?)", (dept, p["id"], p["title"], p["csv_en"][0], 0, "fail load " + str(e)[:50], TODAY))
            continue
        con.execute("INSERT INTO harvest_all_log VALUES (?,?,?,?,?,?,?)", (dept, p["id"], p["title"], p["csv_en"][0], rows, "ok" if rows else "empty", TODAY))
        n += 1
        if n % 100 == 0:
            con.commit()
            print("loaded", n, "db MB", round(os.path.getsize(DB) / 1e6, 1), flush=True)
    con.commit()
    print("done", n, "tables; db MB", round(os.path.getsize(DB) / 1e6, 1), flush=True)
    print(con.execute("SELECT status, count(*) FROM harvest_all_log GROUP BY 1").fetchall())


if __name__ == "__main__":
    main()
