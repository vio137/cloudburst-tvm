import json
import urllib.request

for d in ["2020-06-01", "2021-01-01", "2021-03-01"]:
    url = ("https://previous-runs-api.open-meteo.com/v1/forecast?latitude=8.4833&longitude=76.95"
           f"&start_date={d}&end_date={d}&hourly=temperature_850hPa&timezone=UTC")
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "t/1"}), timeout=60)
        j = json.loads(r.read().decode())
        vals = [v for v in j.get("hourly", {}).get("temperature_850hPa", []) if v is not None]
        print(f"{d}: non-null {len(vals)}")
    except Exception as e:
        print(f"{d}: ERROR {e}")
