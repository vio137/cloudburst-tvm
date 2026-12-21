"""Fetch Thiruvananthapuram (WMO 43371) soundings from the University of Wyoming
upper-air archive, 2016-2026, and cache a compact text copy per sounding.

Usage:
    python3 scripts/fetch_uwyo.py inventory   # write the list of available soundings
    python3 scripts/fetch_uwyo.py fetch       # download any soundings not yet cached
    python3 scripts/fetch_uwyo.py pack        # pack cache into data/raw/uwyo_soundings_2016_2026.txt.gz

The archive was rebuilt in 2025: the old /cgi-bin/sounding endpoint is gone and the
current one is /wsgi/sounding. A station is only retrievable when its `src` is named
(FM35 for the classic TEMP reports, BUFR for the newer binary reports); `src=UNKNOWN`
returns 404 for most post-2015 dates.
"""
import os
import re
import sys
import time
import urllib.request
import urllib.error
import gzip
import hashlib
import random
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "https://weather.uwyo.edu/wsgi/sounding"
STATION = "43371"
YEARS = range(2016, 2027)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
CACHE = os.path.join(RAW, "uwyo_cache")
INV = os.path.join(RAW, "inventory")

UA = {"User-Agent": "cloudburst-tvm-research/1.0 (student project; contact via repo)"}


def get(url, tries=5, polite=False):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (429, 500, 502, 503, 504):
                # the archive names its own cooldown: "try again in N seconds"
                body = ""
                try:
                    body = e.read().decode("utf-8", "replace")
                except Exception:
                    pass
                m = re.search(r"try again in (\d+) seconds", body)
                wait = int(m.group(1)) + 2 if m else min(90, 5 * (2 ** i)) + random.uniform(0, 2)
                print(f"    rate limited, waiting {wait}s", flush=True)
                time.sleep(wait)
                continue
            raise
        except Exception:
            time.sleep(2 * (i + 1))
    return None


def inventory(year):
    path = os.path.join(INV, f"{year}.html")
    if os.path.exists(path) and os.path.getsize(path) > 2000:
        return open(path).read()
    html = get(f"{BASE}?datetime={year}-01-01%2000:00:00&id={STATION}&src=UNKNOWN&type=INVENTORY")
    if html is None:
        return ""
    os.makedirs(INV, exist_ok=True)
    open(path, "w").write(html)
    time.sleep(1)
    return html


LINK_RE = re.compile(r'href="/wsgi/sounding\?src=([A-Z0-9]+)&(?:amp;)?datetime=([0-9-]+) ([0-9:]+)&(?:amp;)?id=43371')


def discover():
    out = []
    for y in YEARS:
        html = inventory(y)
        for src, date, tm in LINK_RE.findall(html):
            out.append((date, tm[:2], src))
    # dedupe, prefer FM35 over BUFR for the same time
    best = {}
    for date, hh, src in out:
        key = (date, hh)
        if key not in best or (src == "FM35" and best[key] == "BUFR"):
            best[key] = src
    return sorted((d, h, s) for (d, h), s in best.items())


def extract_csv(text):
    """Parse UWyo TEXT:CSV into (rows, {}) with rows = [p, z, t, td, rh, mixr, wdir, wspd]."""
    rows = []
    for line in text.split("\n"):
        parts = [x.strip() for x in line.split(",")]
        if len(parts) < 13 or not parts[3] or not parts[3][0].isdigit():
            continue
        try:
            p_ = float(parts[3]); z = float(parts[4]); t = float(parts[5]); td = float(parts[6])
            rh = float(parts[8]); mx = float(parts[10]); wd = float(parts[11]); ws = float(parts[12])
        except (ValueError, IndexError):
            continue
        rows.append([p_, z, t, td, rh, mx, wd, ws])
    return rows


def fetch_one(item):
    date, hh, src = item
    key = date.replace("-", "") + hh
    path = os.path.join(CACHE, key + ".txt")
    if os.path.exists(path) and os.path.getsize(path) > 200:
        return key, "cached"
    url = f"{BASE}?src={src}&datetime={date}%20{hh}:00:00&id={STATION}&type=TEXT:CSV"
    text = get(url)
    if text is None:
        return key, "missing"
    rows = extract_csv(text)
    if len(rows) < 5:
        return key, "empty"
    with open(path, "w") as fh:
        fh.write(f"# {date} {hh}Z {src} station=43371\n")
        fh.write("P Z T TD RH MIXR WDIR WSPD\n")
        for r in rows:
            fh.write(" ".join(f"{v:g}" for v in r) + "\n")
    return key, "ok"


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "fetch"
    os.makedirs(CACHE, exist_ok=True)
    items = discover()
    open(os.path.join(RAW, "sounding_list.txt"), "w").write(
        "\n".join(f"{d} {h} {s}" for d, h, s in items) + "\n")
    print(f"available soundings: {len(items)}")
    if cmd == "inventory":
        return
    if cmd == "pack":
        out = os.path.join(RAW, "uwyo_soundings_2016_2026.txt.gz")
        keys = sorted(os.listdir(CACHE))
        with gzip.open(out, "wt", compresslevel=9) as gz:
            for k in keys:
                gz.write(open(os.path.join(CACHE, k)).read())
        print(f"packed {len(keys)} soundings -> {out} ({os.path.getsize(out)/1e6:.1f} MB)")
        return
    # deterministic shuffle: a partial run is then a random sample across years,
    # not a block of whichever years came first
    items = sorted(items, key=lambda it: hashlib.md5((it[0] + it[1]).encode()).hexdigest())
    polite = cmd == "polite"
    todo = [it for it in items
            if not os.path.exists(os.path.join(CACHE, it[0].replace('-', '') + it[1] + '.txt'))]
    print(f"to fetch: {len(todo)}")
    stats = {}
    t0 = time.time()
    if polite:
        # one request at a time with a fixed delay: the archive rate-limits bursts
        for n, it in enumerate(todo, 1):
            key, status = fetch_one(it)
            stats[status] = stats.get(status, 0) + 1
            if n % 25 == 0:
                print(f"  {n}/{len(todo)} {stats} {time.time()-t0:.0f}s", flush=True)
            time.sleep(1.5)
        print("done", stats, f"{time.time()-t0:.0f}s")
        return
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = {ex.submit(fetch_one, it): it for it in todo}
        for n, f in enumerate(as_completed(futs), 1):
            key, status = f.result()
            stats[status] = stats.get(status, 0) + 1
            if n % 100 == 0:
                print(f"  {n}/{len(todo)} {stats} {time.time()-t0:.0f}s", flush=True)
    print("done", stats, f"{time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
