"""Pick the worked example the app ships with.

The example should be a real event from the dataset - so the demo shows the app doing its
job rather than scoring a quiet day - and one the exported model actually flags, so the
drivers panel has something to explain. Both facts are stated in the app walkthrough.

Run: python3 scripts/pick_example.py
"""
import json
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def predict(model, row):
    if model["kind"] == "logistic":
        z = model["intercept"]
        for i, f in enumerate(model["features"]):
            v = row.get(f, model["feature_medians"][f])
            if v is None or pd.isna(v):
                v = model["feature_medians"][f]
            z += model["coef"][i] * ((v - model["mean"][i]) / model["scale"][i])
        return 1 / (1 + pow(2.718281828459045, -z))
    raise SystemExit("only the logistic export is handled here")


def main():
    model = json.load(open(os.path.join(ROOT, "docs", "model.json")))
    df = pd.read_csv(os.path.join(ROOT, "data", "features.csv"), parse_dates=["time"])
    pos = df[df.label == 1].copy()
    pos["p"] = [predict(model, r) for _, r in pos.iterrows()]
    pos = pos.sort_values("p", ascending=False)
    best = pos.iloc[0]
    print(f"chosen: {best['time']}  probability {best['p']*100:.1f}%  "
          f"max 6h rain {best['max6h_rain']:.1f} mm")
    print(pos[["time", "p", "max6h_rain"]].head(5).to_string(index=False))
    stamp = best["time"].strftime("%Y%m%d%H")
    path = os.path.join(ROOT, "data", "raw", "uwyo_cache", stamp + ".txt")
    lines = ["# " + best["time"].strftime("%Y-%m-%d %HZ") + " launch, Thiruvananthapuram (43371)",
             "# pressure(hPa) height(m) temp(C) dewpoint(C)"]
    for line in open(path).read().strip().split("\n")[2:]:
        f = line.split()
        if len(f) >= 4:
            lines.append(f"  {float(f[0]):7.1f} {float(f[1]):6.0f} {float(f[2]):6.1f} {float(f[3]):6.1f}")
    open(os.path.join(ROOT, "data", "example_sounding.txt"), "w").write("\n".join(lines) + "\n")
    print("wrote data/example_sounding.txt")


if __name__ == "__main__":
    main()
