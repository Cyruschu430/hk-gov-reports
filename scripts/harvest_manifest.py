#!/usr/bin/env python3
"""Scan every data.gov.hk package and record its usable resources into data/manifest.json.

Output per package: id, dept, title, and the list of CSV URLs (plus resource formats).
Also prints a coverage summary: packages with >=1 CSV, per department, with a fetchable English CSV.
"""
import json, os, re, urllib.request, urllib.parse, concurrent.futures as cf, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "manifest.json")
UA = {"User-Agent": "Mozilla/5.0"}


def get(url, timeout=60):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read().decode())


def show(pid):
    for attempt in range(3):
        try:
            return get("https://data.gov.hk/en-data/api/3/action/package_show?" + urllib.parse.urlencode({"id": pid}))
        except Exception:
            time.sleep(1 + attempt)
    return None


def is_cn(url):
    n = url.rsplit("/", 1)[-1].lower()
    return bool(re.search(r"(?:^|[_/.-])(tc|chi|sc|chs|cn)(?:[_/.-]|$)", n)) or "/tc/" in url.lower() or "/chi/" in url.lower()


def main():
    ids = get("https://data.gov.hk/en-data/api/3/action/package_list")["result"]
    out = []
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for i, d in enumerate(ex.map(show, ids)):
            if not d or not d.get("success"):
                continue
            r = d["result"]
            res = r.get("resources") or []
            csvs = [x.get("url", "") for x in res if (x.get("format") or "").upper() == "CSV"]
            out.append({"id": r.get("name") or r["id"], "title": r.get("title_en") or r.get("title") or "",
                        "formats": sorted({(x.get("format") or "?") for x in res}),
                        "csv": csvs, "csv_en": [u for u in csvs if not is_cn(u)]})
            if (i + 1) % 500 == 0:
                print("scanned", i + 1, flush=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w"), ensure_ascii=False)
    print("packages", len(out))
    withcsv = [p for p in out if p["csv"]]
    withen = [p for p in out if p["csv_en"]]
    print("with any CSV", len(withcsv), "| with an English-looking CSV", len(withen))
    depts = {}
    for p in out:
        dep = p["id"].split("-")[1] if p["id"].startswith("hk-") else "other"
        d = depts.setdefault(dep, [0, 0, 0])
        d[0] += 1
        d[1] += bool(p["csv"])
        d[2] += bool(p["csv_en"])
    for dep, (a, b, c) in sorted(depts.items(), key=lambda kv: -kv[1][2])[:25]:
        print(f"{dep:12s} pkgs {a:4d} csv {b:4d} en_csv {c:4d}")


if __name__ == "__main__":
    main()
