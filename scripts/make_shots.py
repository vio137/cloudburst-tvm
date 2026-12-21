"""Run the real build commands and render each one, with its actual output, as an image.

The images are generated from commands executed by this script at build time - they are not
mock-ups. They are renderings of captured text rather than screen grabs of a terminal, because
the build machine is headless; docs/walkthrough-model.md says so explicitly.

Run: python3 scripts/make_shots.py [id ...]
Writes: docs/shots/<id>.png and docs/shots/captured.json
"""
import json
import os
import subprocess
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "shots")

FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

SHOTS = [
    ("station", "Audit every cached sounding for station 43371, and try to feed in the wrong one",
     "python3 scripts/check_station.py", 10),
    ("psl", "Fetch the pressure-level profiles from NOAA PSL",
     "python3 scripts/fetch_psl.py 2024", 8),
    ("features", "Build the feature matrix from the profiles and join the rainfall label",
     "python3 scripts/build_features_psl.py", 18),
    ("label", "Count what each rainfall threshold would leave to learn from",
     "python3 -c \"import pandas as pd;d=pd.read_csv('data/features_psl.csv');m=d.max6h_rain;n=len(d);print('rows',n);[print(f'{t:5.1f} mm  positives {int((m>=t).sum()):5d}  base rate {(m>=t).mean()*100:5.2f}%') for t in (35,30,25,20,16.3)]\"", 10),
    ("train", "Train on profiles with forward-chaining folds, then score the measured balloons",
     "python3 scripts/train_psl.py", 30),
    ("calibration", "The calibration layer fitted on the measured balloons",
     "python3 -c \"import json;print(json.dumps(json.load(open('models/metrics.json'))['calibration'],indent=2))\"", 34),
    ("export", "Inspect the exported model the browser will run",
     "python3 -c \"import json;m=json.load(open('models/model.json'));print('kind:',m['kind']);print('trees:',len(m.get('trees',[])));print('features:',len(m['features']));print('raw threshold: %.4f'%m['threshold']);print('trained:',m['train_range'],'on',m['n_train_rows'],'profiles');print('measured check:',m['measured_check']);print('calibration:',m.get('calibration'))\"", 14),
    ("thermo-check", "Check the browser port against the Python implementation",
     "python3 scripts/check_thermo.py", 12),
    ("export-check", "Check the browser's tree walk against Python on one row",
     "python3 scripts/check_export.py", 8),
    ("serve", "Serve the app locally and read it back",
     "python3 -c \"import http.server,socketserver,threading,urllib.request,os;os.chdir('docs');h=http.server.SimpleHTTPRequestHandler;h.log_message=lambda *a,**k:None;s=socketserver.TCPServer(('127.0.0.1',8766),h);t=threading.Thread(target=s.serve_forever,daemon=True);t.start();r=urllib.request.urlopen('http://127.0.0.1:8766/index.html');b=r.read().decode();print('HTTP',r.status,len(b),'bytes');print('title:',b.split('<title>')[1].split('</title>')[0]);print('model.json:',len(urllib.request.urlopen('http://127.0.0.1:8766/model.json').read()),'bytes');print('record.json:',len(urllib.request.urlopen('http://127.0.0.1:8766/record.json').read()),'bytes');s.shutdown()\"", 10),
]


def font(size):
    for p in FONT_PATHS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def render(shot_id, title, command, output, width=1000):
    f_cmd = font(15)
    f_out = font(14)
    f_ttl = font(17)
    pad, lh = 22, 20
    lines = []
    for raw in output.split("\n"):
        for piece in textwrap.wrap(raw, width=int((width - 2 * pad) / 8.1)) or [""]:
            lines.append(piece)
    lines = lines[:48]
    height = 92 + lh * (len(lines) + 2)
    img = Image.new("RGB", (width, height), "#11161d")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, width, 34], fill="#1b2430")
    d.ellipse([12, 11, 24, 23], fill="#ff5f57")
    d.ellipse([30, 11, 42, 23], fill="#febc2e")
    d.ellipse([48, 11, 60, 23], fill="#28c840")
    d.text((72, 9), title, font=f_ttl, fill="#c8d3e0")
    d.text((pad, 46), "$ " + command, font=f_cmd, fill="#7fd1a0")
    y = 72
    for line in lines:
        d.text((pad, y), line, font=f_out, fill="#d6dee8")
        y += lh
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, shot_id + ".png")
    img.save(path)
    return path


def main():
    wanted = sys.argv[1:] or [s[0] for s in SHOTS]
    captured = {}
    cpath = os.path.join(OUT, "captured.json")
    if os.path.exists(cpath):
        captured = json.load(open(cpath))
    for shot_id, title, command, max_lines in SHOTS:
        if shot_id not in wanted:
            continue
        p = subprocess.run(command, shell=True, cwd=ROOT, capture_output=True, text=True)
        out = (p.stdout or "") + (p.stderr or "")
        out = "\n".join(out.strip().split("\n")[:max_lines])
        captured[shot_id] = {"title": title, "command": command,
                             "exit_code": p.returncode, "output": out}
        path = render(shot_id, title, command, out)
        print(f"{shot_id}: exit {p.returncode}, {len(out)} chars -> {os.path.relpath(path, ROOT)}")
    json.dump(captured, open(cpath, "w"), indent=2)


if __name__ == "__main__":
    main()
