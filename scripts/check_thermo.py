"""Check that the browser port (site/thermo.js) agrees with the Python implementation.

Computes the indices for a sample of real soundings both ways and reports the largest
absolute difference per feature. Exits non-zero if any feature disagrees by more than 0.01.

Run: python3 scripts/check_thermo.py
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import thermo  # noqa: E402

KEYS = ("cape_sb", "cin_sb", "cape_ml", "cape_mu", "lifted_index", "k_index", "total_totals",
        "sweat", "showalter", "precipitable_water", "lapse_700_500", "shear_0_6km",
        "freezing_level", "lcl_p", "rh_sfc", "dd_700")

JS = """
const fs = require('fs');
const T = require('./site/thermo.js');
const cases = JSON.parse(fs.readFileSync('/tmp/thermo_cases.json'));
const out = [];
for (const c of cases) {
  const r = T.indices(c.levels);
  out.push(Object.fromEntries(Object.keys(c.py).map(k => [k, r[k]])));
}
console.log(JSON.stringify(out));
"""


def main(n=6):
    profiles = []
    with open(os.path.join(ROOT, "data", "clean", "profiles.jsonl")) as fh:
        for i, line in enumerate(fh):
            if i % 97 == 0:
                profiles.append(json.loads(line))
            if len(profiles) >= n:
                break
    cases = []
    for r in profiles:
        idx = thermo.indices(r["levels"])
        cases.append({"time": r["time"], "levels": r["levels"],
                      "py": {k: idx.get(k) for k in KEYS}})
    json.dump(cases, open("/tmp/thermo_cases.json", "w"))

    js = subprocess.run(["node", "-e", JS], cwd=ROOT, capture_output=True, text=True)
    if js.returncode != 0:
        print("node failed:", js.stderr[:400])
        return 1
    jsout = json.loads(js.stdout)

    worst = 0.0
    print(f"{'feature':22s} {'max abs diff':>12s}")
    for k in KEYS:
        d = 0.0
        for c, j in zip(cases, jsout):
            a, b = c["py"].get(k), j.get(k)
            if a is None or b is None:
                continue
            d = max(d, abs(a - b))
        worst = max(worst, d)
        print(f"{k:22s} {d:12.3f}")
    print(f"\ncompared {len(cases)} soundings, {len(KEYS)} features")
    print(f"largest absolute difference: {worst:.6f}")
    return 0 if worst < 0.01 else 2


if __name__ == "__main__":
    sys.exit(main())
