#!/usr/bin/env python3
"""Retry failed harvests with browser-like headers (and an unverified TLS context for broken chains).

Reuses decode/load_text/tname from harvest_all.py. Only touches rows whose status starts with 'fail'.
"""
import sqlite3, ssl, sys, urllib.request, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harvest_all import DB, decode, load_text, tname, TODAY

HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
       "Accept": "text/csv,text/html,application/json,*/*;q=0.8",
       "Accept-Language": "en-HK,en;q=0.9"}
CTX = ssl._create_unverified_context()


def fetch(u):
    try:
        raw = urllib.request.urlopen(urllib.request.Request(u, headers=HDR), timeout=90, context=CTX).read(20_000_001)
        return raw
    except Exception as e:
        return str(e)[:70]


def main():
    con = sqlite3.connect(DB)
    rows = con.execute("SELECT package, title, url, status, dept FROM harvest_all_log WHERE status LIKE 'fail%'").fetchall()
    rows = [r for r in rows if r[3].startswith("fail HTTP") or "SSL" in r[3] or "timed out" in r[3]]
    print("retry", len(rows))
    ok = 0
    for pkg, title, url, st, dept in rows:
        raw = fetch(url)
        if isinstance(raw, str):
            con.execute("UPDATE harvest_all_log SET status=? WHERE package=?", ("fail " + raw, pkg))
            continue
        if len(raw) > 20_000_000:
            con.execute("UPDATE harvest_all_log SET status=? WHERE package=?", ("fail too-big", pkg))
            continue
        text, enc = decode(raw)
        if text is None:
            con.execute("UPDATE harvest_all_log SET status=? WHERE package=?", ("fail " + enc, pkg))
            continue
        if text.lstrip()[:1] == "<":
            con.execute("UPDATE harvest_all_log SET status=? WHERE package=?", ("fail html", pkg))
            continue
        try:
            n = load_text(con, tname(pkg), text)
        except Exception as e:
            con.execute("UPDATE harvest_all_log SET status=? WHERE package=?", ("fail load " + str(e)[:50], pkg))
            continue
        con.execute("UPDATE harvest_all_log SET rows=?, status=? WHERE package=?", (n, "ok" if n else "empty", pkg))
        ok += 1
    con.commit()
    print("recovered", ok)
    print(con.execute("SELECT status, count(*) FROM harvest_all_log GROUP BY 1 ORDER BY 2 DESC").fetchall()[:8])


if __name__ == "__main__":
    main()
