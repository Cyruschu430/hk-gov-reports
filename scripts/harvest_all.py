#!/usr/bin/env python3
"""Harvest every data.gov.hk package that offers an English CSV into data/hk_gov_open_data.sqlite.

v2 fixes over v1:
  * unpacks ZIP / gunzips gzip bodies, decodes UTF-16 BOM files, scores Big5 vs latin-1 instead of blind fallback
  * detects the real header row (titles/blank lines precede it in many C&SD files)
  * full-width pass before creating the table (v1 sized columns from the first 50 rows only)
  * table name carries a 4-char hash of the package id, so two packages cannot overwrite each other
"""
import csv, gzip, hashlib, io, json, os, re, sqlite3, urllib.request, zipfile, datetime, concurrent.futures as cf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAN = os.path.join(ROOT, "data", "manifest.json")
DB = os.path.join(ROOT, "data", "hk_gov_open_data.sqlite")
UA = {"User-Agent": "Mozilla/5.0"}
TODAY = datetime.date.today().isoformat()
MAX_BYTES = 20_000_000
NUM = re.compile(r"^-?[\d,.%\s]+$")


def fetch(u):
    try:
        raw = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return None, "too-big"
        return raw, "ok"
    except Exception as e:
        return None, str(e)[:70]


def decode(raw):
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = gzip.decompress(raw)
        except Exception:
            return None, "bad-gzip"
    if raw[:2] == b"PK":
        try:
            z = zipfile.ZipFile(io.BytesIO(raw))
            csvs = [n for n in z.namelist() if n.lower().endswith(".csv")]
            if not csvs:
                return None, "zip-no-csv"
            raw = z.read(max(csvs, key=lambda n: z.getinfo(n).file_size))
        except Exception:
            return None, "bad-zip"
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace"), "utf-16"
    for enc in ("utf-8-sig", "big5hkscs", "latin-1"):
        try:
            t = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        if enc == "big5hkscs":
            cjk = sum(1 for ch in t[:5000] if 0x4E00 <= ord(ch) <= 0x9FFF)
            if cjk < 20:
                continue
        ctrl = sum(1 for ch in t[:5000] if ord(ch) < 9 or 14 <= ord(ch) < 32)
        if ctrl > 20:
            return None, "binary"
        return t, enc
    return None, "decode"


def detect_header(rows):
    best, bi = -1, 0
    for i, r in enumerate(rows[:12]):
        cells = [c.strip() for c in r if c.strip()]
        if len(cells) < 2:
            continue
        nonnum = sum(1 for c in cells if not NUM.match(c))
        if nonnum >= len(cells) * 0.5 and len(cells) * 2 + nonnum > best:
            best, bi = len(cells) * 2 + nonnum, i
    return bi


def load_text(con, table, text):
    try:
        rows = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error:
        rows = [ln.split(",") for ln in text.splitlines()]
    rows = [r for r in rows if any(c.strip() for c in r)]
    if len(rows) < 2:
        return 0
    h = detect_header(rows)
    width = max(len(r) for r in rows)
    hdr = rows[h]
    cols = []
    for i in range(width):
        c = re.sub(r"\W+", "_", (hdr[i] if i < len(hdr) else "").strip()).strip("_").lower()[:40] or f"c{i}"
        cols.append(c if c not in cols else f"{c}_{i}")
    con.execute(f'DROP TABLE IF EXISTS "{table}"')
    con.execute(f'CREATE TABLE "{table}"(' + ",".join(f'"{c}" TEXT' for c in cols) + ")")
    data = rows[h + 1:]
    con.executemany(f'INSERT INTO "{table}" VALUES (' + ",".join("?" * width) + ")",
                    [(r + [""] * (width - len(r)))[:width] for r in data])
    return len(data)


def tname(pid):
    if pid.startswith("hk-"):
        dept, rest = pid[3:].split("-", 1) if "-" in pid[3:] else (pid[3:], "")
    else:
        dept, rest = "other", pid
    rest = re.sub(r"[^a-z0-9]+", "_", rest.lower()).strip("_")[:40]
    return f"d_{dept}_{rest}_{hashlib.md5(pid.encode()).hexdigest()[:4]}"


def main():
    man = json.load(open(MAN))
    todo = [p for p in man if p.get("csv_en")]
    if os.path.exists(DB):
        os.rename(DB, DB + ".v1.bak")
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE harvest_all_log(dept TEXT, package TEXT, title TEXT, url TEXT, rows INTEGER, status TEXT, retrieved TEXT)")
    print("to fetch", len(todo), flush=True)
    pq = cf.ThreadPoolExecutor(max_workers=6)
    futs = {pq.submit(fetch, p["csv_en"][0]): p for p in todo}
    n = 0
    stats = {}
    for fut in cf.as_completed(futs):
        p = futs[fut]
        raw, why = fut.result()
        dept = p["id"][3:].split("-")[0] if p["id"].startswith("hk-") else "other"
        if raw is None:
            con.execute("INSERT INTO harvest_all_log VALUES (?,?,?,?,?,?,?)", (dept, p["id"], p["title"], p["csv_en"][0], 0, "fail " + why, TODAY))
            continue
        text, enc = decode(raw)
        if text is None:
            con.execute("INSERT INTO harvest_all_log VALUES (?,?,?,?,?,?,?)", (dept, p["id"], p["title"], p["csv_en"][0], 0, "fail " + enc, TODAY))
            continue
        if text.lstrip()[:1] == "<":
            con.execute("INSERT INTO harvest_all_log VALUES (?,?,?,?,?,?,?)", (dept, p["id"], p["title"], p["csv_en"][0], 0, "fail html", TODAY))
            continue
        table = tname(p["id"])
        try:
            rows = load_text(con, table, text)
        except Exception as e:
            con.execute("INSERT INTO harvest_all_log VALUES (?,?,?,?,?,?,?)", (dept, p["id"], p["title"], p["csv_en"][0], 0, "fail load " + str(e)[:50], TODAY))
            continue
        con.execute("INSERT INTO harvest_all_log VALUES (?,?,?,?,?,?,?)", (dept, p["id"], p["title"], p["csv_en"][0], rows, "ok" if rows else "empty", TODAY))
        stats[enc] = stats.get(enc, 0) + 1
        n += 1
        if n % 200 == 0:
            con.commit()
            print("loaded", n, "db MB", round(os.path.getsize(DB) / 1e6, 1), flush=True)
    con.commit()
    print("done", n, "tables; db MB", round(os.path.getsize(DB) / 1e6, 1))
    print("decoders", stats)
    print(con.execute("SELECT status, count(*) FROM harvest_all_log GROUP BY 1 ORDER BY 2 DESC").fetchall())


if __name__ == "__main__":
    main()
