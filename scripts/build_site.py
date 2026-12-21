"""Assemble the static site: copy the exported model and figures, embed a worked example.

Run after train.py:  python3 scripts/build_site.py
Writes: site/model.json, site/figs/*.png, and the EXAMPLE constant inside site/app.js
"""
import json
import os
import re
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")


def pick_example():
    """A real sounding that the label marks as an event, so the demo is not a null case."""
    import pandas as pd
    df = pd.read_csv(os.path.join(ROOT, "data", "features.csv"), parse_dates=["time"])
    pos = df[df.label == 1].sort_values("max6h_rain", ascending=False)
    if pos.empty:
        pos = df.sort_values("max6h_rain", ascending=False)
    row = pos.iloc[0]
    stamp = row["time"].strftime("%Y%m%d%H")
    path = os.path.join(ROOT, "data", "raw", "uwyo_cache", stamp + ".txt")
    lines = ["# " + row["time"].strftime("%Y-%m-%d %HZ") + " launch, Thiruvananthapuram (43371)",
             "# pressure(hPa) height(m) temp(C) dewpoint(C)"]
    for line in open(path).read().strip().split("\n")[2:]:
        f = line.split()
        if len(f) >= 4:
            lines.append(f"  {float(f[0]):7.1f} {float(f[1]):6.0f} {float(f[2]):6.1f} {float(f[3]):6.1f}")
    return "\n".join(lines), row


def main():
    shutil.copy(os.path.join(ROOT, "models", "model.json"), os.path.join(SITE, "model.json"))
    figs_src = os.path.join(ROOT, "docs", "figs")
    figs_dst = os.path.join(SITE, "figs")
    os.makedirs(figs_dst, exist_ok=True)
    for f in os.listdir(figs_src):
        if f.endswith(".png"):
            shutil.copy(os.path.join(figs_src, f), os.path.join(figs_dst, f))

    example, row = pick_example()
    app_path = os.path.join(SITE, "app.js")
    app = open(app_path).read()
    app = re.sub(r'const EXAMPLE = `[^`]*`;',
                 "const EXAMPLE = `" + example.replace("`", "") + "`;", app, flags=re.S)
    open(app_path, "w").write(app)
    print(f"example: {row['time']}  label={row['label']}  max 6h rain={row['max6h_rain']:.1f} mm")
    print(f"copied model.json and {len(os.listdir(figs_dst))} figures into site/")


if __name__ == "__main__":
    main()
