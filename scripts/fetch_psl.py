"""Fetch NCEP/NCAR R1 pressure-level profiles for the Thiruvananthapuram grid point from NOAA PSL.

The Wyoming archive rate-limits and the Open-Meteo ERA5 archive does not expose pressure levels,
so the gap-free training set comes from PSL's public THREDDS service instead: no account, no key,
2.5 degree grid, four times daily, back to 1948.

One request per variable-year, restricted to the single grid cell nearest the station. The
OPeNDAP ascii response is parsed straight out of the text, so no netCDF library is needed.

Run: python3 scripts/fetch_psl.py [2020 2021 ...]
Writes: data/raw/psl/<var>.<year>.json.gz
"""
import gzip
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "raw", "psl")
BASE = "https://psl.noaa.gov/thredds/dodsC/Datasets/ncep.reanalysis/pressure"

# nearest 2.5 degree cell to 8.4833 N, 76.95 E on the R1 grid
LATI, LONI = 33, 31
LEVELS = [1000, 925, 850, 700, 600, 500, 400, 300, 250, 200, 150, 100, 70, 50, 30, 20, 10]
VARS = ["air", "rhum", "hgt", "uwnd", "vwnd"]
# R1 stores humidity on 8 pressure levels, everything else on 17
NLEVELS = {"rhum": 8}
UA = {"User-Agent": "cloudburst-tvm-research/1.0"}


def days_in_year(y):
    return 366 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 365


def ntimes(var, year):
    """R1 lags, so the current year has fewer steps than 365*4: ask the dataset."""
    u = f"{BASE}/{var}.{year}.nc.dds"
    r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60)
    for line in r.read().decode().split("\n"):
        if line.strip().startswith("Float32 " + var + "[time"):
            return int(line.split("time = ")[1].split("]")[0])
    return days_in_year(year) * 4


def url_for(var, year):
    n = ntimes(var, year)
    nl = NLEVELS.get(var, 17)
    return (f"{BASE}/{var}.{year}.nc.ascii?"
            f"{var}[0:1:{n-1}][0:1:{nl-1}][{LATI}:1:{LATI}][{LONI}:1:{LONI}]")


def parse_ascii(text, var):
    """Return values[t][level] from an OPeNDAP ascii grid response."""
    body = text.split("---------------------------------------------")
    if len(body) < 2:
        raise ValueError("unexpected response shape")
    rows = {}
    pat = re.compile(r"\[(\d+)\]\[(\d+)\](?:\[\d+\])*,\s*(-?\d+\.?\d*(?:[eE][-+]?\d+)?)")
    for line in body[1].split("\n"):
        m = pat.search(line)
        if m:
            rows[(int(m.group(1)), int(m.group(2)))] = float(m.group(3))
    if not rows:
        raise ValueError("no values parsed")
    nl = NLEVELS.get(var, 17)
    nt = max(t for t, _ in rows) + 1
    grid = [[rows.get((t, lv)) for lv in range(nl)] for t in range(nt)]
    return grid


def fetch(var, year):
    path = os.path.join(OUT, f"{var}.{year}.json.gz")
    if os.path.exists(path):
        return "cached", None
    url = url_for(var, year)
    last = None
    for attempt in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=240)
            grid = parse_ascii(r.read().decode("utf-8", "replace"), var)
            os.makedirs(OUT, exist_ok=True)
            with gzip.open(path, "wt") as fh:
                lv = LEVELS[:NLEVELS.get(var, 17)]
                json.dump({"var": var, "year": year, "levels": lv, "grid": grid}, fh)
            return "ok", len(grid)
        except Exception as e:
            last = e
            time.sleep(5 * (attempt + 1))
    return "failed", str(last)[:80]


def main():
    years = [int(a) for a in sys.argv[1:]] or list(range(2016, 2027))
    for y in years:
        for var in VARS:
            status, info = fetch(var, y)
            print(f"{y} {var:5s} {status} {info if info is not None else ''}", flush=True)


if __name__ == "__main__":
    main()
