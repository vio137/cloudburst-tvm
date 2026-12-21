# How the web app was made

The app is a static page. There is no backend, no build step and no dependency: `docs/`
contains an `index.html`, two JavaScript files, a stylesheet, the exported model, the record
payload and three figures. GitHub Pages serves that directory directly.

The screenshots in this document are real captures of the live page at
https://vio137.github.io/cloudburst-tvm/, taken with a headless browser pointed at the deployed
URL - not mock-ups. (The terminal images in [walkthrough-model.md](walkthrough-model.md) are
renderings of captured output, and that document says so; these are actual screen captures.)

---

## The three ways in

**1. A date in the record** (the default view). Pick a date and a launch hour; the page shows
the model's probability for that launch next to what actually happened, so the answer is
checkable at a glance rather than taken on trust.

![Record mode](shots/09-app-record.png)

**2. A future date.** No radiosonde exists for a date that has not happened, so the page builds
a profile from the Open-Meteo forecast for the station point and scores that. The result is
labelled forecast-based everywhere it appears, and the page says how many levels the profile
had and that nothing was zero-filled.

![Forecast mode](shots/11-app-forecast.png)

**3. A pasted sounding.** Any profile can be pasted and scored, which is how the app can answer
for a date outside both the record and the forecast horizon, if you have the sounding.

---

## Step 1 - Export the model in a form a browser can evaluate

`scripts/train.py` writes `models/model.json`. For a logistic regression that is the entire
model in plain numbers: standardisation means and scales, 32 coefficients, an intercept, the
alert threshold, and the training medians used to fill anything a caller does not supply.

![Exported model](shots/06-model.png)

The page evaluates it in four lines:

```js
let z = MODEL.intercept;
for (let i = 0; i < f.length; i++)
  z += MODEL.coef[i] * ((val(x, f[i]) - MODEL.mean[i]) / MODEL.scale[i]);
return 1 / (1 + Math.exp(-z));
```

If the boosted trees had won, the same file would carry `kind: "gbdt"` with the trees as arrays
of feature indices, thresholds, children and leaf values, and the page would walk them. That
path is implemented in `docs/app.js` and was exercised during development; the logistic
regression won on the pooled evaluation, so that is what ships.

## Step 2 - Bundle the record so a date can be scored without a network call

`scripts/build_site.py` writes `docs/record.json`: one row per sounding the model can answer
for, holding the launch time, the observed outcome, the 6-hour peak rainfall and the 32-feature
vector in model order.

```
1782 rows, 405 kB
```

405 kB is small enough to ship with the page and avoids a round trip on every date change. The
raw profiles are not bundled - a date does not need to draw the sounding, only to score it.

## Step 3 - Port the thermodynamics, then prove the port is exact

The pasted-sounding and forecast paths both need CAPE, the lifted index and the rest computed
in the browser. `docs/thermo.js` is a direct port of `scripts/thermo.py` - same functions, same
order, same clamps.

A port that is "close enough" is not good enough when the numbers are the product, so the two
implementations are checked against each other on real soundings:

```bash
python3 scripts/check_thermo.py
```

![Thermodynamics check](shots/07-thermo-check.png)

Six real soundings, sixteen indices, largest absolute difference 0.000000. The check exits
non-zero if any feature disagrees by more than 0.01.

## Step 4 - Build a profile from a forecast

The forecast path calls Open-Meteo's forecast endpoint for 8.4833 N, 76.95 E with the
pressure-level variables it needs:

```
temperature_850hPa, relative_humidity_850hPa, geopotential_height_850hPa,
wind_speed_850hPa, wind_direction_850hPa     (and the same for 12 pressure levels)
surface_pressure, temperature_2m, relative_humidity_2m
```

Wind speed comes back in km/h and is converted to m/s; relative humidity is converted to a
dewpoint inside `thermo.js`; levels the forecast does not return are left out rather than
filled with zeros. The endpoint sends `access-control-allow-origin: *`, so the static page can
call it directly with no proxy.

The horizon is capped at 16 days. A date beyond that gets a plain message instead of a number.

## Step 5 - Explain the number, don't just print it

The page shows what moved the prediction. For each feature it re-runs the model with that one
input set to the training median and reports the difference in percentage points. That works
identically for the logistic regression and for a tree ensemble, needs no library, and is
honest about what it is: a one-at-a-time sensitivity, not a causal decomposition.

## Step 6 - Serve it and check it actually loads

```bash
cd docs && python3 -m http.server 8000
```

![Serve](shots/08-serve.png)

The captured check fetches `index.html` and `model.json` over HTTP and reports the status, the
title and the model size, so a broken relative path fails loudly rather than silently showing
an empty page.

## Step 7 - Publish

Pages is enabled on the `main` branch, `/docs` folder, through the Pages API:

```bash
curl -X POST -H "Authorization: token $TOKEN" \
  https://api.github.com/repos/vio137/cloudburst-tvm/pages \
  -d '{"source":{"branch":"main","path":"/docs"}}'
```

Script tags carry a version query (`app.js?v=6`) because GitHub Pages caches aggressively and a
stale `app.js` against a fresh `index.html` is a confusing failure.

---

## What the page deliberately does not do

- It does not call a server for the record or the model. Only the forecast lookup leaves the
  browser, and the page says so.
- It does not hide the model's weakness: the measured metrics, the base rate and the training
  range are on the page, next to the prediction.
- It does not call the output a cloudburst probability. It says extreme-rain probability and
  states the definition underneath.
- It does not present a forecast-based number as a measurement. That label is on the result
  itself, not in a footnote.
