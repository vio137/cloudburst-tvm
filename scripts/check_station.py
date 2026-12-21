"""Prove that every record in this build belongs to station 43371, and that the guard refuses others.

The original request named station 72672, which is Riverton, Wyoming. Nothing from 72672 may
appear anywhere, so the check has two halves: an audit of every cached file, and a live attempt to
feed the cleaner a record from the wrong station to show it is refused rather than merely absent.
"""
import glob
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clean_soundings import STATION, read_raw  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
files = sorted(glob.glob(os.path.join(ROOT, "data", "raw", "uwyo_cache", "*.txt")))

ok = 0
others = {}
for f in files:
    with open(f, errors="replace") as fh:
        head = fh.readline()
    if f"station={STATION}" in head:
        ok += 1
    else:
        key = head.strip()[:60] or "(empty header)"
        others[key] = others.get(key, 0) + 1

print(f"cached sounding files: {len(files):,}")
print(f"  header carries station={STATION}: {ok:,}")
print(f"  anything else: {len(files) - ok:,}" + (f" {others}" if others else ""))

wrong = os.path.join(tempfile.gettempdir(), "wrong_station.txt")
with open(wrong, "w") as fh:
    fh.write("# 2016-02-03 00Z FM35 station=72672\n")
    fh.write("-----------------------------------------------------------------------------\n")
    fh.write("   PRES   HGHT   TEMP   DWPT\n")
    fh.write("   1000    100    5.0    1.0\n")
try:
    read_raw(wrong)
    print("\nguard: FAILED - the cleaner accepted a 72672 record")
    sys.exit(1)
except ValueError as e:
    print(f"\nguard: refused a station=72672 record -> ValueError({e})")
os.remove(wrong)
