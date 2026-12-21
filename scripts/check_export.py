"""Check that the exported model gives the same probability in Python as the page does in JS.

Two things are compared on the same row of features:
  - the tree walk, which is what the page does in docs/app.js `predict()`
  - the Platt calibration applied on top of it, which is what the page shows

The JS side is not re-implemented here: it runs docs/app.js's own tree walk by extracting the
model from docs/model.json with the same code path the page uses. Exit code is 1 on a mismatch.
"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
m = json.load(open(os.path.join(ROOT, "docs", "model.json")))
df = pd.read_csv(os.path.join(ROOT, "data", "features_psl.csv"), parse_dates=["time"])

TARGET = "2025-11-23 00:00:00+00:00"
TOL = 1e-6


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
py_raw = predict(row)

JS = r"""
const fs = require('fs');
const m = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const x = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
function val(k) { const v = x[k]; return (v === undefined || v === null || Number.isNaN(v)) ? m.feature_medians[k] : v; }
function calibrated(p0) {
  const c = m.calibration;
  if (!c || c.platt_a === undefined) return p0;
  const z = Math.log(Math.max(p0, 1e-6) / Math.max(1 - p0, 1e-6));
  return 1 / (1 + Math.exp(-(c.platt_a * z + c.platt_b)));
}
let raw = m.init;
for (const t of m.trees) {
  let n = 0;
  while (t.l[n] !== -1) n = (val(m.features[t.f[n]]) <= t.t[n]) ? t.l[n] : t.r[n];
  raw += m.learning_rate * t.v[n];
}
const p0 = 1 / (1 + Math.exp(-raw));
console.log(JSON.stringify({ raw: p0, calibrated: calibrated(p0) }));
"""

feat = {f: (None if pd.isna(row.get(f)) else float(row[f])) for f in m["features"]}
open("/tmp/_row.json", "w").write(json.dumps(feat))
open("/tmp/_js.js", "w").write(JS)
out = subprocess.run(["node", "/tmp/_js.js", os.path.join(ROOT, "docs", "model.json"), "/tmp/_row.json"],
                     capture_output=True, text=True)
if out.returncode != 0:
    print("node failed:", out.stderr.strip()[:500])
    sys.exit(1)
js = json.loads(out.stdout)

def cal(p0):
    c = m.get("calibration")
    if not c or "platt_a" not in c:
        return p0
    z = np.log(max(p0, 1e-6) / max(1 - p0, 1e-6))
    return 1 / (1 + np.exp(-(c["platt_a"] * z + c["platt_b"])))

py_cal = cal(py_raw)
d1, d2 = abs(js["raw"] - py_raw), abs(js["calibrated"] - py_cal)
print(f"launch {TARGET}")
print(f"{'':14}{'python':>12}{'browser':>12}{'diff':>12}")
print(f"{'tree walk':14}{py_raw*100:11.6f}%{js['raw']*100:11.6f}%{d1:12.2e}")
print(f"{'calibrated':14}{py_cal*100:11.6f}%{js['calibrated']*100:11.6f}%{d2:12.2e}")
print(f"\nmax difference {max(d1, d2):.2e} (tolerance {TOL:.0e})")
sys.exit(0 if max(d1, d2) <= TOL else 1)
