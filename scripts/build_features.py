"""Feature build: cleaned soundings -> convective indices -> rainfall label.

Input : data/clean/profiles.jsonl (from scripts/clean_soundings.py)
        data/raw/openmeteo_precip_hourly.json
Output: data/features.csv, data/build_report.json

Label definition
----------------
An event is 20 mm or more of rain in any 6-hour window that starts between the
sounding time and 18 hours after it, so it completes inside the 24 hours after
launch. See docs/data-sources.md and the README for why this threshold.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import thermo  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILES = os.path.join(ROOT, "data", "clean", "profiles.jsonl")

THRESHOLD_MM = 20.0
WINDOW_H = 6
HORIZON_H = 24


def load_rain():
    p = os.path.join(ROOT, "data", "raw", "openmeteo_precip_hourly.json")
    d = json.load(open(p))
    h = d["hourly"]
    s = pd.Series(h["precipitation"], index=pd.to_datetime(h["time"], utc=True)).astype(float)
    return s, d


def load_profiles():
    out = []
    for line in open(PROFILES):
        r = json.loads(line)
        out.append((datetime.fromisoformat(r["time"]), r["levels"]))
    return out


def label_for(ts, rain):
    end = ts + timedelta(hours=HORIZON_H)
    seg = rain.loc[ts:end]
    if len(seg) < HORIZON_H:
        return None, None
    mx = float(seg.rolling(WINDOW_H).sum().max())
    return (1 if mx >= THRESHOLD_MM else 0), mx


def main():
    rain, meta = load_rain()
    profiles = load_profiles()
    rows, dropped = [], {"no_indices": 0, "no_rain": 0, "duplicate": 0}
    seen = set()
    for ts, levels in profiles:
        if ts in seen:
            dropped["duplicate"] += 1
            continue
        seen.add(ts)
        idx = thermo.indices(levels)
        if idx is None:
            dropped["no_indices"] += 1
            continue
        lab, max6 = label_for(ts, rain)
        if lab is None:
            dropped["no_rain"] += 1
            continue
        r = {"time": ts, "year": ts.year, "month": ts.month, "hour": ts.hour,
             "label": lab, "max6h_rain": max6}
        r.update({k: v for k, v in idx.items() if not isinstance(v, dict)})
        rows.append(r)
    df = pd.DataFrame(rows).sort_values("time").reset_index(drop=True)
    df["month_sin"] = np.sin(2 * np.pi * df["month"] / 12)
    df["month_cos"] = np.cos(2 * np.pi * df["month"] / 12)
    df["is_00z"] = (df["hour"] == 0).astype(int)
    out = os.path.join(ROOT, "data", "features.csv")
    df.to_csv(out, index=False)
    rep = {
        "profiles_read": len(profiles),
        "rows": len(df),
        "dropped_after_cleaning": dropped,
        "date_min": str(df["time"].min()),
        "date_max": str(df["time"].max()),
        "label_threshold_mm_6h": THRESHOLD_MM,
        "positives": int(df["label"].sum()),
        "base_rate": float(df["label"].mean()),
        "by_hour": {int(k): {"n": int(v), "pos": int(df[df.hour == k]["label"].sum())}
                    for k, v in df.groupby("hour").size().items()},
        "by_year": {int(k): {"n": int(v), "pos": int(df[df.year == k]["label"].sum())}
                    for k, v in df.groupby("year").size().items()},
        "rain_grid": {"lat": meta["latitude"], "lon": meta["longitude"],
                      "hours": len(rain), "from": str(rain.index[0]), "to": str(rain.index[-1]),
                      "nulls": int(rain.isna().sum())},
    }
    json.dump(rep, open(os.path.join(ROOT, "data", "build_report.json"), "w"), indent=2)
    print(json.dumps({k: rep[k] for k in ("profiles_read", "rows", "positives", "base_rate",
                                          "date_min", "date_max")}, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
