# How the web app was made

The app is a static page: no backend, no build step, no dependency. `docs/` holds `index.html`,
two JavaScript files, a stylesheet, the exported model, the record payload and three figures, and
GitHub Pages serves that directory as it stands.

The screenshots of the page below are real captures of the deployed site at
https://vio137.github.io/cloudburst-tvm/. The terminal images in this document and in
[walkthrough-model.md](walkthrough-model.md) are renderings of captured output, and both
documents say so where they appear.

Every step has the same shape as the model walkthrough: **what** was done, **why** that and not
the alternative, with the number that decided it, and **proof**.

---

## The three ways in, and what each one is actually scoring

| Mode | What it scores | Is it measured? |
|---|---|---|
| A date in the record | an R1 **reanalysis profile** for that launch time | No - it is a model product, the same kind of thing the model learned from |
| A future date | a profile built from the Open-Meteo **forecast** for the station point | No - it is a prediction of a profile |
| A pasted sounding | whatever the user pastes, typically a real radiosonde | **Yes** - the only mode where the input is a measurement |

That table is the reason the labels in the app changed. Record mode used to say "measured launch"
next to each scored row, which was true of the earlier build and false of this one: those rows are
reanalysis profiles. Every place that implied a measurement now says profile, and the forecast
caption says "forecast profile, not the reanalysis grid".

![Record mode](shots/09-app-record.png)

---

## Step 1 - Why the physics is recomputed in the browser at all

**What.** `docs/thermo.js` is a full port of `scripts/thermo.py`: saturation vapour pressure,
LCL, the pseudoadiabatic lapse rate integrated in log pressure over 120 steps, CAPE and CIN with a
virtual-temperature correction, and the derived indices. It runs on any profile the user supplies
or the forecast returns.

**Why not precompute everything server-side, or at training time only.** Two of the three modes
take input that did not exist when the model was trained: a pasted sounding, and a forecast
profile for tomorrow. A page that could only answer from a precomputed table could not answer the
question the app exists for. The alternative, sending the profile to a server to be turned into
indices, would require a backend, an upload of the user's data, and a network round trip for a
calculation that takes milliseconds locally.

**What it costs.** About 12 kB of JavaScript and the obligation to prove the port is exact, which
is Step 3. That obligation is the real price, and it is paid with a check that runs on every
build.

---

## Step 2 - Ship the feature table, not the raw profiles

**What.** `scripts/build_site.py` writes `docs/record.json`: one row per profile the model can
answer for, holding the launch time, the observed outcome, the 6-hour peak rainfall, and the
32-feature vector in model order.

```
7458 rows, 1821 kB
```

**Why the feature table and not the profiles.** The raw profiles for the same record - 7,458 rows
of 17 levels and five fields each - come to roughly 4.4 MB as JSON, and every date change would
then have to recompute 32 indices in the browser, including a 120-step parcel integration per
CAPE variant. The feature table is 1.8 MB and needs no derivation. The raw profiles are not
needed to answer a date; they are needed only to draw a sounding, which the page does not do.

**Why not fetch the row from a server on each date change.** That turns a static page into a
service with an availability problem, and a round trip per click for data that is 1.8 MB in total.
The whole record ships once, cached, and every later interaction is local.

**Why the payload carries the label.** Showing the model's probability next to what actually
happened, including whether it was a hit, a miss or a false alarm, is what makes the number
checkable instead of trusted. That is the entire reason record mode is the default view.

---

## Step 3 - Prove the browser's thermodynamics equal Python's

**What.** `scripts/check_thermo.py` runs both implementations over six real soundings and prints
the largest absolute difference per index.

```bash
python3 scripts/check_thermo.py
```

![Thermodynamics check](shots/thermo-check.png)

```
feature                max abs diff
cape_sb                       0.000
cin_sb                        0.000
cape_ml                       0.000
cape_mu                       0.000
lifted_index                  0.000
k_index                       0.000
total_totals                  0.000
sweat                         0.000
showalter                     0.000
precipitable_water            0.000
...
compared 6 soundings, 16 features
largest absolute difference: 0.000000
```

**Why a check rather than care.** A port that is "close enough" is not good enough when the number
is the product. A sign error in the virtual-temperature correction, or a lapse-rate step applied
in the wrong direction, produces a plausible number that is silently wrong, and no amount of
reading the code reliably finds it. The check exits non-zero if any index disagrees by more than
0.01, so a bad port cannot be published by accident.

**What it found.** This check was failing with exit 1 while the documentation was being written,
because it still pointed at the pre-rename path `site/thermo.js` while the file had moved to
`docs/thermo.js`. The failure was a broken path, not a wrong number, and it is exactly the kind of
thing that would have sat in a green-looking repo if the check had not been run for real.

---

## Step 4 - Prove the browser's tree walk equals Python's, including the calibration

**What.** `scripts/check_export.py` takes one real row of features, runs the Python tree walk,
runs the same walk in node against the same `docs/model.json`, and compares both the raw
probability and the calibrated one.

```bash
python3 scripts/check_export.py
```

![Export check](shots/export-check.png)

```
launch 2025-11-23 00:00:00+00:00
                    python     browser        diff
tree walk       25.442339%  25.442339%    0.00e+00
calibrated       4.239095%   4.239095%    0.00e+00

max difference 0.00e+00 (tolerance 1e-06)
```

**Why this check exists separately from Step 3.** The thermodynamics could be perfect and the
model could still be evaluated wrongly: a tree walk that takes the wrong branch on a tie, or a
calibration applied in the wrong order, gives a wrong number with no symptom. This check also
covers the calibration, because the calibration is now part of what the page displays.

**Why it previously did not count.** The earlier version of this script printed a hard-coded
"browser reported 20.7%" line next to Python's number. That is not a check; it is a sentence that
looks like one. It now runs the browser's own arithmetic and fails on a difference above 1e-6.

---

## Step 5 - Build a profile from a forecast, and label it as one

**What.** The forecast path calls Open-Meteo's forecast endpoint for 8.4833 N, 76.95 E with the
pressure-level variables it needs:

```
temperature_850hPa, relative_humidity_850hPa, geopotential_height_850hPa,
wind_speed_850hPa, wind_direction_850hPa        (and the same for 12 pressure levels)
surface_pressure, temperature_2m, relative_humidity_2m
```

Wind speed arrives in km/h and is converted to m/s, relative humidity is converted to a dewpoint
inside `thermo.js`, and levels the forecast does not return are left out rather than zero-filled.
The endpoint sends `access-control-allow-origin: *`, so a static page can call it directly.

![Forecast mode](shots/11-app-forecast.png)

The capture above is a real forecast run: 23 December 2026 00Z, built from 13 forecast levels,
scoring 0.3%, with the forecast label on the result, the caveat line visible and nothing
zero-filled. The number itself is a forecast for one day and will differ on another day; what the
image is evidence of is the labelling and the level count.

**Why forecast mode is labelled separately, everywhere.** A forecast profile is not a
measurement, and the difference is not cosmetic: the model was trained on reanalysis profiles,
which are themselves a model product but a different one, with a different vertical resolution
and a different humidity treatment. The page states, on the result itself and not in a footnote,
how many levels the forecast returned and that nothing was zero-filled, so a reader can see how
much of a profile the number rests on.

**Why the horizon is capped at 16 days.** That is where the forecast endpoint stops returning
pressure levels. A date beyond it gets a plain message instead of a number, because a number
there would be invented.

---

## Step 6 - Explain the number instead of printing it

**What.** For each feature the page re-runs the model with that one input set to the training
median and reports the change in percentage points.

**Why one-at-a-time and not SHAP.** It needs no library, works identically for a tree ensemble
and for a logistic regression, and is honest about what it is: a sensitivity, not a causal
decomposition. SHAP would be more principled and would mean shipping a few hundred kilobytes of
explainer to say something the target user - someone asking whether tomorrow looks dangerous -
does not need.

---

## Step 7 - Why the alert line sits where it sits

![Metrics panel](shots/12-app-metrics.png)

**What.** The gauge marks one threshold, and every mode is compared against it. It is called the
**evaluation threshold** everywhere it is visible, because that is what it is: a marker of where the
model was judged, not a line anyone should act on. It is the
calibrated line, 7.1%, not the raw model threshold of 10.9%.

**Why the calibrated one.** The raw threshold was chosen on profiles and means something different
after the Platt scale, which is a monotone squeeze: the same cut in ranking terms lands at a much
lower probability. Leaving the raw number on the gauge would have drawn the line in the wrong place
and made every displayed probability look like a false alarm.

**Why that particular value.** It is the F1-optimal cut on the calibration half of the measured
launches (the 1,268 launches up to 2021), chosen there so that the precision and recall reported on
the 2022-onward half are not tuned to the eight events they are measured on. On that check half it
flags 2 of 545 launches, catching 1 of 8 events with 1 false alarm. That is a conservative
operating point and it is unstable at this sample size, which is why the app shows the line with
its counts rather than the probability alone.

**Where the number comes from, in one place.** `boot()` sets `MODEL.threshold` from
`calibration.after.threshold` through `calibratedThreshold()`, and the marker, the caption and the
record verdict all read that one value. The first version of this page read
`MODEL.calibration.threshold`, which `model.json` does not carry, so the marker stayed on the raw
10.9% while this panel printed 7.1% and the verdict compared against 10.9%. A launch scoring 8.4%
read "below the evaluation threshold" with no false-alarm note. If the calibrated threshold is ever
missing, the page now hides the marker and says so in the caption and here, rather than falling back
to the raw number.

---

## Step 7b - Say what the number is, before anyone has to expand anything

**What.** The result block carries one line that is always visible, in every mode: "A research
estimate for a rainfall proxy, not an official cloudburst warning."

**Why it is not in the expandable section.** The full definition and the limitations are in the
section below it and in the README, but a collapsed section is not read. A reading of "below the
evaluation threshold" is easy to take as reassurance, and with a threshold that caught 1 of 8
events on the held-out set, that reassurance is not earned. The line sits directly under the
number so the number cannot be read on its own.

**Why "evaluation threshold" and not "alert threshold".** "Alert" implies a warning someone might
act on; this is a marker of where the model was evaluated. The rename is applied in the caption,
the driver panel, the metrics table and the gauge, so the same thing has the same name wherever it
appears.

## Step 8 - Serve it, then check it actually loads

**What.** The page is served from a local HTTP server and read back over the wire.

```bash
cd docs && python3 -m http.server 8000
```

![Serve](shots/serve.png)

```
HTTP 200 5059 bytes
title: Thiruvananthapuram extreme-rain predictor
model.json: 136801 bytes
record.json: 1864694 bytes
```

**Why read it back instead of opening the file.** A `file://` open does not exercise the paths the
deployed page uses. A wrong relative path, a missing JSON or a case-mismatched filename fails
silently in a browser as a blank panel, and this check turns it into a non-zero exit.

---

## Step 9 - Publish

Pages is enabled on `main`, `/docs`, through the Pages API:

```bash
curl -X POST -H "Authorization: token $TOKEN" \
  https://api.github.com/repos/vio137/cloudburst-tvm/pages \
  -d '{"source":{"branch":"main","path":"/docs"}}'
```

Script tags carry a version query (`app.js?v=10`) because GitHub Pages caches aggressively: a
stale `app.js` against a fresh `index.html` is a confusing failure, and it happened during this
build. A check of the bare URL can still return the previous file for about ten minutes after a
push; appending a query string returns the current one.

---

## What the page deliberately does not do

- It does not call a server for the record or the model. Only the forecast lookup leaves the
  browser, and the page says so.
- It does not hide the model's weaknesses: the calibration table, the base rate, the training
  range and the fact that the record stops on 17 March 2026 are on the page, next to the
  prediction.
- It does not call the output a cloudburst probability. It says extreme-rain probability and
  states the definition underneath.
- It does not present a reanalysis or forecast profile as a measurement, and it does not present
  a calibrated probability as a forecast of what will happen.
