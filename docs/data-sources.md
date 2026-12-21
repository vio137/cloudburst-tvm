# Data sources, and what is wrong with each of them

This project joins two datasets that were never designed to sit together: upper-air
soundings (a vertical profile of the atmosphere at one place and moment) and rainfall
(a gridded estimate of what fell). Everything downstream inherits their limitations, so
they are written down here rather than buried in code comments.

## Soundings: University of Wyoming, station 43371

**What was used.** Station 43371 is Thiruvananthapuram. The archive page the request
pointed at (`weather.uwyo.edu/upperair/sounding.shtml`) defaults its station box to
`72672`, which is Riverton, Wyoming (43.065 N, 108.477 W). No data from 72672 is used
anywhere in this repository; the fetch script writes `station=43371` into every cached
record and the feature builder refuses to read a record that does not carry it.

**The archive changed.** The old `/cgi-bin/sounding` endpoint is gone (404). The current
endpoint is `/wsgi/sounding`, and it will only serve a station when the report source is
named: `src=FM35` for the classic alphanumeric TEMP reports, `src=BUFR` for the newer
binary ones. `src=UNKNOWN` returns 404 for most dates after 2015 even when the data is
there. The inventory for a year (`type=INVENTORY`) lists every available report and its
source, and that inventory is what `scripts/fetch_uwyo.py` reads first.

**Rate limiting is real.** The server answers `503 The server is too busy` when it is
pushed. Twenty concurrent workers earned a block; six to ten workers with retry and
backoff kept a steady ~1 report/second. The fetch is resumable: every report is written
to its own file and an existing file is never re-requested, so a killed run costs nothing.

**Coverage is uneven, and that is the archive's fault, not the pull's.** Reports per year
for this station: 2016: 528, 2017: 193, 2018: 546, 2019: 430, 2020: 248, 2021: 139,
2022: 250, 2023: 145, 2024: 18, 2025: 36, 2026: 679. 2017, 2021, 2024 and 2025 are
genuinely thin in the archive. The model and the train/test split are built around that
gap rather than pretending it is not there.

**Launch hours are not always 00Z and 12Z.** 00Z accounts for 1,895 reports and 12Z for
900. A further 409 evening launches in 2022-2025 are filed under a 23Z header, and eight
reports sit at odd hours. Each record keeps the timestamp it was filed with, because the
label window is anchored on the actual launch time.

### IGRA2 was checked as a gap-filler, and rejected

NOAA's IGRA2 archive also carries station 43371 back to 1928, and it does cover the thin
years better (408 reports in 2024 and 680 in 2025). It was rejected for one reason: for
this station IGRA2 has no humidity. Parsing the whole 2016-2026 record gives 674,212
levels and **zero** with a dewpoint; the field is `-9999` throughout, and the same holds
back through the historical record. Without humidity there is no CAPE, no precipitable
water, no K index and no dewpoint depression, which is most of what the model reads. A
row with the moisture imputed would be a fabricated row, so IGRA2 is not used.

## Rainfall: Open-Meteo historical archive (ERA5)

**What was used.** `archive-api.open-meteo.com`, hourly `precipitation`, at 8.4833 N,
76.95 E (the sounding site), 2016-01-01 to 2026-12-20. 96,168 hours, no missing values.
Annual mean 2,232 mm, which is in the right range for Thiruvananthapuram.

**What it is not.** It is a reanalysis grid cell (~9 km), not a rain gauge. A grid cell
averages over hundreds of square kilometres and over an hour, so it systematically
understates point rainfall extremes. The evidence: across eleven years the largest
one-hour total in this series is 27.8 mm. India Meteorological Department's definition of
a cloudburst is 100 mm in one hour. A label built on the IMD definition would have zero
positive cases in this dataset, and a model trained on an all-negative dataset is not a
model.

**So the target is a stated proxy.** An event is 20 mm or more in any six-hour window
that starts between the sounding time and 18 hours after it (so it completes within 24
hours). See the README for why that number and what happens at other thresholds.

**What would be better.** A gauge record for Thiruvananthapuram (IMD's daily district
rainfall, or the Kerala State Disaster Management Authority's station data) would give a
label that means what the word "cloudburst" means. It is not openly downloadable in bulk,
which is why it is not here.
