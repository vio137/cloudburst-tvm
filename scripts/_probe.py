import urllib.request

for y in [2025, 2026]:
    u = f"https://psl.noaa.gov/thredds/dodsC/Datasets/ncep.reanalysis/pressure/air.{y}.nc.dds"
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "t/1"}), timeout=45)
        t = r.read().decode()
        line = [l for l in t.split("\n") if "air[time" in l]
        print(y, r.status, line[0].strip() if line else t[:100])
    except Exception as e:
        print(y, "ERR", type(e).__name__, str(e)[:100])
