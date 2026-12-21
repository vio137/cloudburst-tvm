"""Cleaning stage: turn the raw cached soundings into an analysable table.

Every exclusion is counted, with its reason, in data/clean/drop_ledger.json. The rules
below are the only cleaning that happens anywhere in the project; nothing is edited by
hand.

Run:  python3 scripts/clean_soundings.py
Writes:
  data/clean/profiles.jsonl     one cleaned profile per line
  data/clean/drop_ledger.json   every reason a record was excluded, with counts
  data/clean/rain_qc.json       the rainfall series checks
"""
import glob
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "data", "raw", "uwyo_cache")
OUT = os.path.join(ROOT, "data", "clean")
STATION = "43371"

# launch hours the archive actually uses for this station (see docs/data-sources.md)
SCHEDULED_HOURS = {0, 11, 12, 23}
P_MIN, P_MAX = 900.0, 1025.0        # hPa, plausible surface pressure at sea level
T_MIN, T_MAX = -95.0, 55.0          # C, plausible level temperature
TOP_P = 400.0                       # a profile must reach this pressure or higher
MIN_LEVELS = 8
MIN_TEMP_LEVELS = 6


def read_raw(path):
    lines = open(path).read().strip().split("\n")
    head = lines[0]
    if f"station={STATION}" not in head:
        raise ValueError("wrong station")
    parts = head.split()
    ts = datetime.strptime(parts[1] + " " + parts[2].rstrip("Z"), "%Y-%m-%d %H").replace(tzinfo=timezone.utc)
    src = parts[3] if len(parts) > 3 else "?"
    levels = []
    for line in lines[2:]:
        f = line.split()
        if len(f) < 8:
            continue
        try:
            levels.append({"p": float(f[0]), "z": float(f[1]), "t": float(f[2]), "td": float(f[3]),
                           "rh": float(f[4]), "wdir": float(f[6]), "wspd": float(f[7])})
        except ValueError:
            continue
    return ts, src, levels


def clean_levels(levels, ledger):
    """Drop individual impossible levels, sort by descending pressure, dedupe."""
    out = []
    for l in levels:
        if not (l["p"] > 0):
            ledger["level_bad_pressure"] += 1
            continue
        if l["t"] is not None and not (T_MIN <= l["t"] <= T_MAX):
            ledger["level_bad_temperature"] += 1
            continue
        if l["t"] is not None and l["td"] is not None and l["td"] > l["t"] + 1.0:
            # dewpoint above temperature by more than rounding: keep the temperature,
            # drop the humidity rather than the level
            l = dict(l, td=None, rh=None)
            ledger["level_dewpoint_above_temperature"] += 1
        out.append(l)
    out.sort(key=lambda l: -l["p"])
    dedup, seen = [], set()
    for l in out:
        if l["p"] in seen:
            ledger["level_duplicate_pressure"] += 1
            continue
        seen.add(l["p"])
        dedup.append(l)
    return dedup


def main():
    os.makedirs(OUT, exist_ok=True)
    ledger = Counter()
    records = {}
    files = sorted(glob.glob(os.path.join(CACHE, "*.txt")))
    for path in files:
        try:
            ts, src, levels = read_raw(path)
        except Exception:
            ledger["file_unreadable_or_wrong_station"] += 1
            try:
                os.remove(path)          # so the fetcher will try it again
            except OSError:
                pass
            continue
        levels = clean_levels(levels, ledger)
        n_temp = sum(1 for l in levels if l["t"] is not None)
        if len(levels) < MIN_LEVELS:
            ledger["too_few_levels"] += 1
            continue
        if n_temp < MIN_TEMP_LEVELS:
            ledger["too_few_temperature_levels"] += 1
            continue
        sfc = levels[0]
        if not (P_MIN <= sfc["p"] <= P_MAX):
            ledger["surface_pressure_out_of_range"] += 1
            continue
        if sfc["t"] is None or sfc["td"] is None:
            ledger["surface_temperature_or_dewpoint_missing"] += 1
            continue
        if levels[-1]["p"] > TOP_P:
            ledger["profile_too_shallow"] += 1
            continue
        if ts.hour not in SCHEDULED_HOURS:
            ledger["off_schedule_launch_hour"] += 1
            continue
        rec = {"time": ts.isoformat(), "hour": ts.hour, "src": src,
               "n_levels": len(levels), "n_temp": n_temp, "levels": levels}
        prev = records.get(ts)
        if prev is not None:
            ledger["duplicate_timestamp_resolved"] += 1
            if n_temp <= prev["n_temp"]:
                continue
        records[ts] = rec

    rows = [records[k] for k in sorted(records)]
    with open(os.path.join(OUT, "profiles.jsonl"), "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")

    # --- rainfall checks
    rain_qc = {}
    p = os.path.join(ROOT, "data", "raw", "openmeteo_precip_hourly.json")
    if os.path.exists(p):
        d = json.load(open(p))["hourly"]
        s = pd.Series(d["precipitation"], index=pd.to_datetime(d["time"], utc=True)).astype(float)
        full = pd.date_range(s.index[0], s.index[-1], freq="h", tz="UTC")
        rain_qc = {
            "hours": int(len(s)),
            "expected_hours": int(len(full)),
            "missing_hours": int(len(full.difference(s.index))),
            "nulls": int(s.isna().sum()),
            "negative_values": int((s < 0).sum()),
            "max_hourly_mm": float(s.max()),
            "mean_hourly_mm": float(s.mean()),
            "annual_mean_mm": float(s.sum() / ((s.index[-1] - s.index[0]).days / 365.25)),
            "duplicate_timestamps": int(s.index.duplicated().sum()),
            "from": str(s.index[0]), "to": str(s.index[-1]),
        }
        json.dump(rain_qc, open(os.path.join(OUT, "rain_qc.json"), "w"), indent=2)

    level_keys = {"level_bad_pressure", "level_bad_temperature",
                  "level_dewpoint_above_temperature", "level_duplicate_pressure"}
    report = {
        "files_seen": len(files),
        "profiles_kept": len(rows),
        "records_excluded": {k: v for k, v in ledger.items() if k not in level_keys},
        "records_excluded_total": sum(v for k, v in ledger.items() if k not in level_keys),
        "level_adjustments": {k: v for k, v in ledger.items() if k in level_keys},
        "by_year": {int(y): int(n) for y, n in
                    pd.Series([r["time"][:4] for r in rows]).value_counts().sort_index().items()},
        "by_hour": {int(h): int(n) for h, n in
                    pd.Series([r["hour"] for r in rows]).value_counts().sort_index().items()},
        "rain": rain_qc,
    }
    json.dump(report, open(os.path.join(OUT, "drop_ledger.json"), "w"), indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
