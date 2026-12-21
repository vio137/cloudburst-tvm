"""Check the exported GBDT gives the same probability in Python as the page does in JS."""
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
m = json.load(open(os.path.join(ROOT, "docs", "model.json")))
df = pd.read_csv(os.path.join(ROOT, "data", "features_psl.csv"), parse_dates=["time"])

TARGET = "2025-11-23 00:00:00+00:00"


def predict(row):
    def val(f):
        v = row.get(f)
        return m["feature_medians"][f] if v is None or pd.isna(v) else v
    if m["kind"] == "logistic":
        z = m["intercept"]
        for i, f in enumerate(m["features"]):
            z += m["coef"][i] * ((val(f) - m["mean"][i]) / m["scale"][i])
        return 1 / (1 + np.exp(-z))
    raw = m["init"]
    for t in m["trees"]:
        node = 0
        while t["l"][node] != -1:
            f = m["features"][t["f"][node]]
            node = t["l"][node] if val(f) <= t["t"][node] else t["r"][node]
        raw += m["learning_rate"] * t["v"][node]
    return 1 / (1 + np.exp(-raw))


row = df[df.time == pd.Timestamp(TARGET)].iloc[0].to_dict()
print("python:", round(predict(row) * 100, 2), "%")
print("browser reported 20.7% for the same launch")
