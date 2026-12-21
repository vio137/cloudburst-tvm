"""Build the feature table from NCEP/NCAR R1 profiles at the Thiruvananthapuram grid point.

Reads data/raw/psl/<var>.<year>.json.gz, assembles one profile per launch (00Z and 12Z),
computes the same indices as the measured pipeline, and joins the same rainfall label.

Run: python3 scripts/build_features_psl.py
Writes: data/features_psl.csv, data/build_report_psl.json
"""
import gzip
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import thermo  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PSL = os.path.join(ROOT, "data", "raw", "psl")
THRESHOLD_MM = 20.0
WINDOW_H = 6
HORIZON_H = 24
LAUNCH_STEPS = {0: 0, 12: 2}     # 4 steps a day: 00, 06, 12, 18


def load_var(var, year):
    p = os.path.join(PSL, f"{var}.{year}.json.gz")
    if not os.path.exists(p):
        return None
    with gzip.open(p, "rt") as fh:
        return json.load(fh)


def profiles_for_year(year):
    data = {v: load_var(v, year) for v in ("air", "rhum", "hgt", "uwnd", "vwnd")}
    if any(d is None for d in data.values()):
        return []
    levels = data["air"]["levels"]
    rh_levels = data["rhum"]["levels"]
    n = len(data["air"]["grid"])
    out = []
    for t in range(n):
        day = t // 4
        hour = (t % 4) * 6
        if hour not in LAUNCH_STEPS:
            continue
        ts = datetime(year, 1, 1, tzinfo=timezone.utc) + timedelta(days=day, hours=hour)
        lv = []
        for i, p in enumerate(levels):
            air = data["air"]["grid"][t][i]
            if air is None:
                continue
            rh = None
            if p in rh_levels:
                rh = data["rhum"]["grid"][t][rh_levels.index(p)]
            u = data["uwnd"]["grid"][t][i]
            v = data["vwnd"]["grid"][t][i]
            wdir = wspd = None
            if u is not None and v is not None:
                wspd = float(np.hypot(u, v))
                wdir = float((270.0 - np.degrees(np.arctan2(v, u))) % 360.0)
            lv.append({"p": float(p), "z": data["hgt"]["grid"][t][i], "t": air - 273.15,
                       "td": None, "rh": rh, "wdir": wdir, "wspd": wspd})
        lv.sort(key=lambda l: -l["p"])
        if len(lv) >= 8 and lv[0]["rh"] is not None:
            out.append((ts, lv))
    return out


def load_rain():
    p = os.path.join(ROOT, "data", "raw", "openmeteo_precip_hourly.json")
    d = json.load(open(p))["hourly"]
    return pd.Series(d["precipitation"], index=pd.to_datetime(d["time"], utc=True)).astype(float)


def label_for(ts, rain):
    seg = rain.loc[ts:ts + timedelta(hours=HORIZON_H)]
    if len(seg) < HORIZON_H:
        return None, None
    mx = float(seg.rolling(WINDOW_H).sum().max())
    return (1 if mx >= THRESHOLD_MM else 0), mx


def main():
    rain = load_rain()
    rows = []
    per_year = {}
    for year in range(2016, 2027):
        profs = profiles_for_year(year)
        per_year[year] = len(profs)
        for ts, levels in profs:
            idx = thermo.indices(levels)
            if idx is None:
                continue
            lab, mx = label_for(ts, rain)
            if lab is None:
                continue
            r = {"time": ts, "year": year, "month": ts.month, "hour": ts.hour,
                 "label": lab, "max6h_rain": mx}
            r.update({k: v for k, v in idx.items() if not isinstance(v, dict)})
            rows.append(r)
        print(f"{year}: {len(profs)} profiles", flush=True)
    df = pd.DataFrame(rows).sort_values("time").reset_index(drop=True)
    df["month_sin"] = np.sin(2 * np.pi * df["month"] / 12)
    df["month_cos"] = np.cos(2 * np.pi * df["month"] / 12)
    df["is_00z"] = (df["hour"] == 0).astype(int)
    df.to_csv(os.path.join(ROOT, "data", "features_psl.csv"), index=False)
    rep = {"rows": len(df), "positives": int(df.label.sum()), "base_rate": float(df.label.mean()),
           "from": str(df.time.min()), "to": str(df.time.max()), "per_year": per_year,
           "positives_by_year": {int(y): int(g.label.sum()) for y, g in df.groupby("year")}}
    json.dump(rep, open(os.path.join(ROOT, "data", "build_report_psl.json"), "w"), indent=2)
    print(json.dumps({k: rep[k] for k in ("rows", "positives", "base_rate", "from", "to")}, indent=2))


if __name__ == "__main__":
    main()
