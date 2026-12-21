"""Fetch hourly pressure-level profiles for the station point from Open-Meteo's ERA5 archive.

One request per year, then keep only the 00Z and 12Z profiles. The archive API is free, needs
no key, and does not rate-limit the way the Wyoming sounding archive does, so this is what
makes a gap-free training set possible.

Run: python3 scripts/fetch_era5_profiles.py [2016 2017 ...]
Writes: data/raw/era5_profiles/<year>.json.gz  -> {level: {...}, rows: [{t, levels:[...]}]}
"""
import gzip
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "raw", "era5_profiles")
LAT, LON = 8.4833, 76.95
LEVELS = [1000, 975, 950, 925, 900, 850, 800, 700, 600, 500, 400, 300, 250, 200, 150, 100]
LAUNCH_HOURS = (0, 12)
UA = {"User-Agent": "cloudburst-tvm-research/1.0"}


def build_url(y):
    vars_ = ["surface_pressure", "temperature_2m", "relative_humidity_2m",
             "wind_speed_10m", "wind_direction_10m"]
    for p in LEVELS:
        vars_ += [f"temperature_{p}hPa", f"relative_humidity_{p}hPa",
                  f"geopotential_height_{p}hPa", f"wind_speed_{p}hPa",
                  f"wind_direction_{p}hPa"]
    # The ERA5 archive endpoint does not expose pressure-level variables (they come back
    # null), but Open-Meteo's previous-runs archive does, and it reaches back to 2021.
    return ("https://previous-runs-api.open-meteo.com/v1/forecast"
            f"?latitude={LAT}&longitude={LON}"
            f"&start_date={y}-01-01&end_date={y}-12-31"
            f"&hourly={','.join(vars_)}&timezone=UTC")


def fetch_year(y):
    path = os.path.join(OUT, f"{y}.json.gz")
    if os.path.exists(path):
        return path, None
    req = urllib.request.Request(build_url(y), headers=UA)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.loads(r.read().decode())
            break
        except Exception as e:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    h = data["hourly"]
    rows = []
    for i, t in enumerate(h["time"]):
        hour = int(t[11:13])
        if hour not in LAUNCH_HOURS:
            continue
        levels = []
        sp = h["surface_pressure"][i]
        if sp:
            levels.append({"p": sp, "z": 60, "t": h["temperature_2m"][i], "td": None,
                           "rh": h["relative_humidity_2m"][i],
                           "wdir": h["wind_direction_10m"][i],
                           "wspd": (h["wind_speed_10m"][i] or 0) / 3.6})
        for p in LEVELS:
            t_ = h[f"temperature_{p}hPa"][i]
            rh = h[f"relative_humidity_{p}hPa"][i]
            if t_ is None or rh is None:
                continue
            ws = h[f"wind_speed_{p}hPa"][i]
            levels.append({"p": p, "z": h[f"geopotential_height_{p}hPa"][i], "t": t_, "td": None,
                           "rh": rh, "wdir": h[f"wind_direction_{p}hPa"][i],
                           "wspd": None if ws is None else ws / 3.6})
        levels.sort(key=lambda l: -l["p"])
        if len(levels) >= 6:
            rows.append({"t": t + "Z", "levels": levels})
    os.makedirs(OUT, exist_ok=True)
    with gzip.open(path, "wt") as fh:
        json.dump({"levels": LEVELS, "rows": rows}, fh)
    return path, len(rows)


def main():
    years = [int(a) for a in sys.argv[1:]] or list(range(2016, 2027))
    for y in years:
        path, n = fetch_year(y)
        size = os.path.getsize(path) / 1024
        print(f"{y}: {'cached' if n is None else str(n) + ' profiles'}  {size:.0f} kB", flush=True)


if __name__ == "__main__":
    main()
