#!/usr/bin/env python3
"""Second-pass harvest: packages with no English CSV but with XLSX / XLS / JSON / XML resources.

Writes tables into the same data/hk_gov_open_data.sqlite (names d_<dept>_<slug>_<hash4>)
and logs to harvest_other_log. Respects the policy: one attempt, no retries around blocks.
"""
import io, json, os, re, sqlite3, sys, urllib.request, urllib.parse, zipfile, datetime, hashlib
import xml.etree.ElementTree as ET
import concurrent.futures as cf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harvest_all import DB, decode, detect_header, tname, TODAY, UA, MAX_BYTES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAN = os.path.join(ROOT, "data", "manifest.json")
ORDER = ["XLSX", "XLS", "JSON", "XML"]


def get(url, timeout=90):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read(MAX_BYTES + 1)


def pkg_resources(pid):
    u = "https://data.gov.hk/en-data/api/3/action/package_show?" + urllib.parse.urlencode({"id": pid})
    d = json.loads(get(u, 60).decode())
    return d["result"].get("resources") or []


def pick(res, fmt):
    for r in res:
        if (r.get("format") or "").upper() == fmt and r.get("url"):
            return r["url"]
    return None


def rows_from_xlsx(raw):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    return [[("" if c is None else str(c)) for c in r] for r in ws.iter_rows(values_only=True)]


def rows_from_xls(raw):
    import xlrd
    wb = xlrd.open_workbook(file_contents=raw)
    sh = wb.sheet_by_index(0)
    return [[("" if c == "" else str(c)) for c in sh.row_values(i)] for i in range(sh.nrows)]


def rows_from_json(raw):
    d = json.loads(raw.decode("utf-8-sig", "replace"))
    if isinstance(d, dict):
        lists = [v for v in d.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
        if lists:
            d = max(lists, key=len)
        else:
            return [["key", "value"]] + [[k, json.dumps(v, ensure_ascii=False)[:5000]] for k, v in d.items()]
    if isinstance(d, list) and d and isinstance(d[0], dict):
        keys = list(dict.fromkeys(k for x in d[:200] for k in x.keys()))
        return [keys] + [[json.dumps(x.get(k, ""), ensure_ascii=False) if isinstance(x.get(k), (dict, list)) else str(x.get(k, "")) for k in keys] for x in d]
    if isinstance(d, list) and d and isinstance(d[0], list):
        return [[str(c) for c in r] for r in d]
    return [["value"]] + [[json.dumps(d, ensure_ascii=False)[:5000]]]


def strip(tag):
    return tag.split("}")[-1]


def rows_from_xml(raw):
    root = ET.fromstring(raw)
    kids = list(root)
    if not kids:
        return []
    tag_counts = {}
    for k in kids:
        tag_counts[strip(k.tag)] = tag_counts.get(strip(k.tag), 0) + 1
    top = max(tag_counts, key=tag_counts.get)
    items = [k for k in kids if strip(k.tag) == top]
    if len(items) < 2:
        return [["tag", "value"]] + [[strip(k.tag), (k.text or "").strip()[:2000]] for k in kids]
    cols = list(dict.fromkeys(strip(c.tag) for it in items[:200] for c in it))
    if not cols:
        return [[top]] + [[(it.text or "").strip()] for it in items]
    out = [cols]
    for it in items:
        row = []
        for col in cols:
            v = ""
            for x in it:
                if strip(x.tag) == col:
                    v = " ".join(x.itertext()).strip()
                    break
            row.append(v[:2000])
        out.append(row)
    return out


def load_rows(con, table, rows):
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if len(rows) < 2:
        return 0
    h = detect_header(rows)
    width = max(len(r) for r in rows)
    hdr = rows[h]
    cols = []
    for i in range(width):
        c = re.sub(r"\W+", "_", str(hdr[i] if i < len(hdr) else "").strip()).strip("_").lower()[:40] or f"c{i}"
        cols.append(c if c not in cols else f"{c}_{i}")
    con.execute(f'DROP TABLE IF EXISTS "{table}"')
    con.execute(f'CREATE TABLE "{table}"(' + ",".join(f'"{c}" TEXT' for c in cols) + ")")
    data = [[("" if x is None else str(x)) for x in (r + [""] * (width - len(r)))[:width]] for r in rows[h + 1:]]
    con.executemany(f'INSERT INTO "{table}" VALUES (' + ",".join("?" * width) + ")", data)
    return len(data)


def work(p):
    url = ""
    for fmt in ORDER:
        if fmt not in p["formats"]:
            continue
        try:
            res = pkg_resources(p["id"])
            url = pick(res, fmt)
            if not url:
                continue
            raw = get(url)
            if len(raw) > MAX_BYTES:
                return p, fmt, url, 0, "fail too-big"
            if fmt == "XLSX":
                rows = rows_from_xlsx(raw)
            elif fmt == "XLS":
                rows = rows_from_xls(raw)
            elif fmt == "JSON":
                rows = rows_from_json(raw)
            else:
                rows = rows_from_xml(raw)
            return p, fmt, url, rows, "ok"
        except Exception as e:
            return p, fmt, url, 0, "fail " + str(e)[:70]
    return p, "", "", 0, "skip"


def main():
    man = json.load(open(MAN))
    todo = [p for p in man if not p.get("csv_en") and any(f in p["formats"] for f in ORDER)]
    print("packages", len(todo))
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS harvest_other_log(dept TEXT, package TEXT, format TEXT, url TEXT, rows INTEGER, status TEXT, retrieved TEXT)")
    done = 0
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for p, fmt, url, rows, st in ex.map(work, todo):
            dept = p["id"][3:].split("-")[0] if p["id"].startswith("hk-") else "other"
            if st == "ok":
                try:
                    n = load_rows(con, tname(p["id"]), rows)
                    st = "ok" if n else "empty"
                except Exception as e:
                    n, st = 0, "fail load " + str(e)[:50]
            else:
                n = 0
            con.execute("INSERT INTO harvest_other_log VALUES (?,?,?,?,?,?,?)", (dept, p["id"], fmt, url, n, st, TODAY))
            done += 1
            if done % 100 == 0:
                con.commit()
                print("done", done, flush=True)
    con.commit()
    print(con.execute("SELECT status, count(*) FROM harvest_other_log GROUP BY 1 ORDER BY 2 DESC").fetchall())
    print("db MB", round(os.path.getsize(DB) / 1e6, 1))


if __name__ == "__main__":
    main()
