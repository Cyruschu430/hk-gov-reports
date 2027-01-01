#!/usr/bin/env python3
"""Harvest English CSV datasets from data.gov.hk across departments into one SQLite DB.

For every package (from a chosen list of prefixes) that offers an English CSV resource,
the CSV is downloaded, and loaded as raw text columns into table `d_<dept>_<slug>`
in data/hk_gov_reports.sqlite. A harvest_log table records what was tried and what was loaded.
"""
import csv, io, json, os, re, sqlite3, sys, urllib.request, urllib.parse, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "harvest")
DB = os.path.join(ROOT, "data", "hk_gov_reports.sqlite")
UA = {"User-Agent": "Mozilla/5.0"}
TODAY = datetime.date.today().isoformat()

DEPTS = ["hk-censtatd", "hk-ugc", "hk-immd", "hk-swd", "hk-ipd", "hk-itc", "hk-reo", "hk-dh", "hk-emsd",
         "hk-td", "hk-fsd", "hk-icac", "hk-afcd", "hk-edb", "hk-lcsd", "hk-wsd", "hk-hd", "hk-bd"]
KEY = re.compile(r"statistic|annual|yearly|monthly|survey|index|population|table|profile|digest", re.I)
CAP = 6          # per department
MAX_BYTES = 8_000_000


def api(path, **q):
    u = "https://data.gov.hk/en-data/api/3/action/" + path + "?" + urllib.parse.urlencode(q)
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read().decode())


def english_csv(resources):
    cands = []
    for r in resources:
        if (r.get("format") or "").upper() != "CSV":
            continue
        u = r.get("url", "")
        name = u.rsplit("/", 1)[-1].lower()
        bad = re.search(r"(^|[/_])(tc|chi|sc|chs|hkt|hks|_tc|_chi|_sc|chi|tc)([/_.]|$)", name)
        if not bad and not re.search(r"_en|eng", name) and "/en/" not in u.lower():
            bad = False
        if not bad:
            cands.append(u)
    return cands[0] if cands else None


def slug(pid, dept):
    s = pid[len(dept) + 1:] if pid.startswith(dept + "-") else pid
    s = re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40]
    return "d_" + dept[3:] + "_" + s


def load(con, table, url):
    fp = os.path.join(RAW, table + ".csv")
    os.makedirs(RAW, exist_ok=True)
    if os.path.exists(fp):
        raw = open(fp, "rb").read()
    else:
        raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()
        if len(raw) > MAX_BYTES:
            return None, len(raw)
        open(fp, "wb").write(raw)
    text = None
    for enc in ("utf-8-sig", "big5hkscs", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    try:
        rows = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error:  # unbalanced quotes or embedded newlines: fall back to line splitting
        rows = [ln.split(",") for ln in text.splitlines()]
    rows = [r for r in rows if any(c.strip() for c in r)]
    if len(rows) < 2:
        return None, len(raw)
    width = max(len(r) for r in rows)
    hdr = rows[0]
    cols = []
    for i in range(width):
        c = re.sub(r"\W+", "_", (hdr[i] if i < len(hdr) else "").strip()).strip("_").lower() or f"c{i}"
        cols.append(c if c not in cols else f"{c}_{i}")
    con.execute(f'DROP TABLE IF EXISTS "{table}"')
    con.execute(f'CREATE TABLE "{table}"(' + ",".join(f'"{c}" TEXT' for c in cols) + ")")
    con.executemany(f'INSERT INTO "{table}" VALUES (' + ",".join("?" * width) + ")",
                    [(r + [""] * (width - len(r)))[:width] for r in rows[1:]])
    return len(rows) - 1, len(raw)


def main():
    ids = api("package_list")["result"]
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS harvest_log(dept TEXT, package TEXT, title TEXT, url TEXT, rows INTEGER, score INTEGER, status TEXT, retrieved TEXT)")
    con.execute("DELETE FROM harvest_log")
    done = 0
    for dept in DEPTS:
        cand = [i for i in ids if i.startswith(dept + "-") and KEY.search(i)]
        cand.sort(key=lambda i: (0 if re.search(r"annual|yearly", i) else 1, i))
        n = 0
        for pid in cand[:CAP * 3]:
            if n >= CAP:
                break
            try:
                pkg = api("package_show", id=pid)["result"]
                url = english_csv(pkg.get("resources", []))
                if not url:
                    continue
                table = slug(pid, dept)
                rows, size = load(con, table, url)
                status = "ok" if rows is not None else f"skip({size})"
                con.execute("INSERT INTO harvest_log VALUES (?,?,?,?,?,?,?,?)",
                            (dept[3:], pid, pkg.get("title_en") or pkg.get("title") or "", url, rows or 0, 0, status, TODAY))
                if rows is not None:
                    n += 1
                    done += 1
                con.commit()
            except Exception as e:
                con.execute("INSERT INTO harvest_log VALUES (?,?,?,?,?,?,?,?)",
                            (dept[3:], pid, "", "", 0, 0, "err " + str(e)[:80], TODAY))
                con.commit()
        print(dept, "tables", n, flush=True)
    print("total tables", done, "db", os.path.getsize(DB))
    con.close()


if __name__ == "__main__":
    main()
