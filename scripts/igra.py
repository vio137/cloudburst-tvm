"""Parse NOAA IGRA2 radiosonde archive files (fixed-width format).

Format reference: NCEI IGRA2 data format,
https://www.ncei.noaa.gov/data/integrated-global-radiosonde-archive/doc/igra2-data-format.txt
Columns below are 1-based as in the spec; Python slices are 0-based.
"""
import gzip
from datetime import datetime, timezone

MISSING = -9999


def parse_igra(text):
    """Yield dicts: station, time (UTC datetime), lat, lon, levels=[dict, ...]."""
    rec = None
    for line in text.splitlines():
        if not line.strip():
            continue
        if line.startswith('#'):
            if rec is not None:
                yield rec
            rec = {
                'station': line[1:12].strip(),
                'time': datetime(int(line[13:17]), int(line[18:20]), int(line[21:23]),
                                 int(line[24:26]) % 24, tzinfo=timezone.utc),
                'hour_reported': int(line[24:26]),
                'lat': None,   # taken from the IGRA2 station list instead
                'lon': None,
                'levels': [],
            }
        else:
            if rec is None:
                continue

            def f(a, b, scale=1.0):
                s = line[a - 1:b].strip()
                if not s:
                    return None
                try:
                    v = int(s)
                except ValueError:
                    return None
                return None if v == MISSING else v / scale

            rec['levels'].append({
                'lvltyp1': f(1, 2), 'lvltyp2': f(4, 5), 'etime': f(7, 8),
                'p': f(10, 15, 100.0),      # Pa -> hPa
                'z': f(17, 21),             # m
                't': f(23, 27, 10.0),       # 0.1 C -> C
                'td': f(29, 33, 10.0),      # 0.1 C -> C
                'wdir': f(35, 39),          # deg
                'wspd': f(41, 45, 10.0),    # m/s (x10 in file)
            })
    if rec is not None:
        yield rec


def read_igra(path):
    if path.endswith('.gz'):
        with gzip.open(path, 'rt') as fh:
            return list(parse_igra(fh.read()))
    with open(path) as fh:
        return list(parse_igra(fh.read()))


def subset(src_path, out_path, y0=2016, y1=2026, station='INM00043371'):
    """Write a gzipped copy of the raw IGRA lines for one station and year range."""
    keep, buf, keep_flag = [], [], [False]
    with open(src_path) as fh:
        for line in fh:
            if line.startswith('#'):
                if buf and keep_flag[0]:
                    keep.extend(buf)
                buf = [line]
                y = int(line[13:17])
                keep_flag = [y0 <= y <= y1 and line[1:12].strip() == station]
            elif line.strip():
                buf.append(line)
    if buf and keep_flag[0]:
        keep.extend(buf)
    with gzip.open(out_path, 'wt') as fh:
        fh.writelines(keep)
    return len(keep)
