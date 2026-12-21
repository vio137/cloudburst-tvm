"""Assemble the static site: model, figures, worked example, and the record payload.

Run after train.py:  python3 scripts/build_site.py
Writes: docs/model.json, docs/figs/*.png, docs/record.json, and the EXAMPLE constant in docs/app.js

docs/record.json holds one row per sounding that the date picker can answer for: the launch
time, the observed outcome, and the feature vector the model reads (in model.feature order,
so the file stays small).
"""
import json
import os
import re
import shutil

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "docs")


def main():
    shutil.copy(os.path.join(ROOT, "models", "model.json"), os.path.join(SITE, "model.json"))
    model = json.load(open(os.path.join(SITE, "model.json")))
    features = model["features"]

    figs_src = os.path.join(ROOT, "docs", "figs")
    os.makedirs(os.path.join(SITE, "figs"), exist_ok=True)
    for f in os.listdir(figs_src):
        src = os.path.join(figs_src, f)
        dst = os.path.join(SITE, "figs", f)
        if f.endswith(".png") and os.path.abspath(src) != os.path.abspath(dst):
            shutil.copy(src, dst)

    df = pd.read_csv(os.path.join(ROOT, "data", "features_psl.csv"), parse_dates=["time"])
    df = df.dropna(subset=["cape_sb", "lifted_index", "k_index", "precipitable_water"])
    med = model["feature_medians"]
    rows = []
    for _, r in df.sort_values("time").iterrows():
        vec = []
        for f in features:
            v = r.get(f)
            vec.append(None if pd.isna(v) else round(float(v), 3))
        rows.append({"t": r["time"].strftime("%Y-%m-%dT%H:%MZ"), "y": int(r["label"]),
                     "r": round(float(r["max6h_rain"]), 1), "f": vec})
    payload = {"features": features, "rows": rows}
    out = os.path.join(SITE, "record.json")
    json.dump(payload, open(out, "w"), separators=(",", ":"))
    print(f"docs/record.json: {len(rows)} rows, {os.path.getsize(out)/1024:.0f} kB")

    # worked example: a real event the model flags, from data/example_sounding.txt
    ex_path = os.path.join(ROOT, "data", "example_sounding.txt")
    if os.path.exists(ex_path):
        ex = open(ex_path).read().strip()
        app = open(os.path.join(SITE, "app.js")).read()
        app = re.sub(r"const EXAMPLE = `[^`]*`;", "const EXAMPLE = `" + ex + "`;", app, flags=re.S)
        open(os.path.join(SITE, "app.js"), "w").write(app)
        print("worked example:", ex.split("\n")[0])


if __name__ == "__main__":
    main()
