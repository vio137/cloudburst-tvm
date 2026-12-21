"""Measure the archive's throughput: how many records land per cooldown cycle.

Fetches missing records one at a time until the server returns its cooldown, then reports
how many landed, how long that took, and how long the cooldown is. Prints the arithmetic for
whatever number of records are still missing.

Run: python3 scripts/measure_rate.py
"""
import os
import re
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import fetch_uwyo as F  # noqa: E402
import functools
print = functools.partial(print, flush=True)


def main():
    items = F.discover()
    cache = F.CACHE
    todo = [it for it in items
            if not os.path.exists(os.path.join(cache, it[0].replace("-", "") + it[1] + ".txt"))]
    print(f"missing: {len(todo)}")
    ok = 0
    t0 = time.time()
    cooldown = None
    for it in todo:
        date, hh, src = it
        url = f"{F.BASE}?src={src}&datetime={date}%20{hh}:00:00&id={F.STATION}&type=TEXT:CSV"
        try:
            req = urllib.request.Request(url, headers=F.UA)
            with urllib.request.urlopen(req, timeout=45) as r:
                text = r.read().decode("utf-8", "replace")
            rows = F.extract_csv(text)
            if len(rows) >= 5:
                key = date.replace("-", "") + hh
                with open(os.path.join(cache, key + ".txt"), "w") as fh:
                    fh.write(f"# {date} {hh}Z {src} station=43371\n")
                    fh.write("P Z T TD RH MIXR WDIR WSPD\n")
                    for row in rows:
                        fh.write(" ".join(f"{v:g}" for v in row) + "\n")
                ok += 1
        except urllib.error.HTTPError as e:
            if e.code == 429:
                body = e.read().decode("utf-8", "replace")
                m = re.search(r"try again in (\d+) seconds", body)
                cooldown = int(m.group(1)) if m else None
                break
            continue
        except Exception:
            continue
        if time.time() - t0 > 55:
            break
    elapsed = time.time() - t0
    print(f"landed {ok} records in {elapsed:.0f}s before the server cooled us down")
    if cooldown:
        cycle = elapsed + cooldown
        print(f"cooldown after the burst: {cooldown}s")
        print(f"one full cycle = {elapsed:.0f}s of fetching + {cooldown}s waiting = {cycle:.0f}s "
              f"for {ok} records")
        remaining = len(todo) - ok
        if ok:
            print(f"remaining {remaining} records at {ok/cycle*60:.1f} records/min "
                  f"-> {remaining/(ok/cycle)/60:.0f} minutes")
    else:
        print("no cooldown hit inside the window")


if __name__ == "__main__":
    main()
