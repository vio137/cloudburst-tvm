# Cloudburst-proxy prediction for Thiruvananthapuram

Can a radiosonde tell you that the next 24 hours will bring extreme rain to
Thiruvananthapuram? This repository builds the answer end to end: it pulls ten years of
upper-air soundings for WMO station **43371**, derives the standard convective indices from
each profile, labels every sounding against observed rainfall, trains a classifier, and ships
it as a single-page web app that runs the model in the browser with no server.

**Live app:** https://vio137.github.io/cloudburst-tvm/
**Research date:** 21 December 2026. Every approval claim, price and data range below is as of that date.

---

## The question, stated so it cannot be misread

The model predicts **extreme rain in the 24 hours after a sounding**, not a literal
cloudburst. That distinction is not pedantry; it is the whole reason the target is defined
the way it is (see [The label](#the-label)).

A cloudburst, as the India Meteorological Department defines it, is 100 mm of rain in one
hour. The rainfall dataset used here cannot resolve that: its largest one-hour total across
eleven years is 27.8 mm. A label built on the IMD definition would produce zero positive
cases, and a classifier trained on zero positives is not a classifier. So the target is a
stated proxy - **20 mm or more in any six-hour window within 24 hours of the launch** - and
every number in this repository should be read against that definition, not against the
word "cloudburst".

---

## Headline results

Trained on 7,458 soundings with 193 extreme-rain cases (a base rate of 2.6%), the model separates the held-out years with a pooled ROC AUC of **0.76** (95% CI 0.72-0.81) and average precision of **0.184** against a base rate of 0.032. At its evaluation threshold it catches 39 of 120 events, with 178 false alarms.

The gradient-boosted trees beat the logistic baseline on pooled average precision (0.184 vs 0.145), so the trees are what ships; their ROC AUC is 0.76 against 0.77.

Read those honestly: the feature table holds 7,458 labelled soundings and the model is fitted on the 7,458 of them that have every core index. It is better than chance and probably useful as a screening signal, but 120 positive cases cannot establish a precise operating point. Treat the ranking as informative and the probability as approximate.

---

## Where the training data comes from, and why it changed

The first build trained on measured radiosondes. It had to stop: the Wyoming archive serves one
launch per request, rate-limits with a timed cooldown that outlasts a single command, and after a
genuine attempt only 2,024 of its 3,212 records for this station were retrievable. A model trained
on two thirds of the launches, with 2024 and 2025 almost empty, is not the model that was asked for.

So the training set is now **model profiles, not balloons**:

| | Source | Coverage | Why this one |
|---|---|---|---|
| Training | NCEP/NCAR R1 pressure-level profiles, NOAA PSL, 2.5 deg grid cell at 7.5N 77.5E | 2016-01-01 to 2026-03-17, 00Z and 12Z, 7,458 profiles | Public, no account, no key, and no rate limit that matters: one OPeNDAP request per variable-year. Complete coverage of every day. |
| Independent check | Measured UWyo soundings, station 43371 | 2,024 records downloaded, 1,813 usable | Never used in training. This is the test of whether a model fitted to a coarse reanalysis transfers to real balloons. |

Three alternatives were tried and rejected, each for a stated reason:

- **Open-Meteo's ERA5 archive** (the obvious choice, since the rainfall label already comes from
  it) does not serve pressure-level variables at all. Every `temperature_850hPa`-style variable
  comes back null, under every model setting, and their documentation lists only surface and
  mean-sea-level pressure. Surface pressure alone cannot make a sounding.
- **Open-Meteo's previous-runs archive** does serve pressure levels, and it works, but it only
  reaches back to 2021. Five years was not better than the ten R1 gives.
- **Copernicus CDS** would give true ERA5 pressure levels, but it needs an account and an API key
  tied to a person's email. That is not a decision to make on someone's behalf for a data source.

NCEP/NCAR R1 is a coarser reanalysis than ERA5: 2.5 degrees rather than ~9 km, 17 pressure levels
rather than a full sounding, and a humidity field that stops at 300 hPa - in the files served by
PSL, relative humidity is present on only **8 pressure levels** (1000, 925, 850, 700, 600, 500,
400, 300 hPa). It is also 75 years long
and free of any rate limit, which is what made complete coverage possible. The cost is real and it
is measured below.

## The data, and what is wrong with each source

Full detail in [docs/data-sources.md](docs/data-sources.md). The short version:

| | Source | Coverage | Main limitation |
|---|---|---|---|
| Training profiles | NCEP/NCAR R1 pressure levels, NOAA PSL, grid cell 7.5 N 77.5 E | 7,458 profiles, 2016-01-01 to 2026-03-17 | 2.5 deg grid, humidity on 8 pressure levels only, and the 2026 file stops in March |
| Independent check | University of Wyoming upper-air archive, station 43371 | 1,813 usable launches, 2016-01-01 to 2026-03-17 | Uneven year to year; the archive is thin in 2017, 2021, 2024 and 2025 |
| Rainfall label | Open-Meteo historical archive (ERA5), 8.4833 N 76.95 E | Hourly, 2016-01-01 to 2026-12-20, no gaps | A ~9 km reanalysis grid cell, not a rain gauge, so it understates point extremes |

### Why the record ends on 17 March 2026

The rainfall label runs to 20 December 2026. The profiles do not. The R1 files this model reads
stop in March, and it is the source that stops, not the fetch:

| Check | Result |
|---|---|
| `air.2026.nc` on PSL, live `.dds` | `time = 304` slots, 4 per day = 76 days, ending 17 March 2026 |
| `air.2026.nc`, file last modified | 2026-03-19, and unchanged since |
| `air.2025.nc`, the year before | `time = 1460`, a complete year, last modified 2026-01-27 |
| `ncep.reanalysis2` (the companion R2 product), 2026 | `time = 236`, 59 days - shorter still |
| `air.2027.nc` | does not exist |

So R1 publishes a year's file after the year ends, and its current-year file is a partial stub
that has not grown since March. There is no R1-family product that reaches the present, and
splicing a different reanalysis onto the tail would put two different assimilation systems inside
one feature series - a mismatch that would show up as a change in the features that is not a
change in the weather. A gap is the honest choice here. ERA5 does reach the present and is the
right product for it, but Copernicus requires a personal account, which is the user's decision,
not this build's.

The model, the record in the app and every metric below are therefore complete from January 2016
to 17 March 2026, and the nine months after that are absent, not predicted. The app says so next
to its metrics.

Two things worth stating plainly, because they are easy to get wrong:

**The station number in the original request was wrong.** 72672 is Riverton, Wyoming. The
correct WMO number for Thiruvananthapuram is 43371. No data from 72672 appears anywhere in
this repository: the fetcher writes `station=43371` into every cached record and
`scripts/clean_soundings.py` refuses to read a record that does not carry it.

**NOAA's IGRA2 archive cannot be used as a gap-filler here.** It carries the station back to
1928 and has better coverage in the thin years, but for 43371 its records have no humidity:
674,212 levels parsed across 2016-2026, zero with a dewpoint. Verified by hand against UWyo
for the same launch - temperatures agree exactly, dewpoint is `-9999` throughout. Without
humidity there is no CAPE, no precipitable water and no K index, so IGRA2 rows cannot carry
the features the model reads.

---

## Does a model built on reanalysis transfer to real balloons?

This is the number worth reading first. The model is fitted on NCEP R1 profiles and then asked
to score 1,813 measured soundings it has never seen - real launches, real instruments,
with all the mess that a 2.5-degree grid does not have.

| | Training profiles (NCEP R1) | Measured soundings (UWyo, independent) |
|---|---|---|
| Rows | 7,458 | 1,813 |
| Positive cases | 193 | 30 |
| Base rate | 2.59% | 1.65% |
| ROC AUC | 0.761 | 0.779 (95% CI 0.70-0.85) |
| Average precision | 0.184 | 0.065 |
| Brier score | 0.0288 | 0.0282 |
| Mean predicted probability | - | 0.084 |
| Precision at the training threshold | - | 3.9% |
| Recall at the training threshold | - | 60% |

Read it as follows. The ranking survives the transfer: on real balloons the model still puts
events above non-events, at ROC AUC 0.779 (95% CI 0.70-0.85) against a 1.65%
base rate. The *level* does not survive as it comes out of the tree model: mean predicted
probability on the balloons is 0.084 against a true rate of 1.65%, so the raw
number is several times too high there. Coarse-grid profiles are smoother and warmer aloft than a
real sounding, and the model learns that smoothness.

### Recalibrating the displayed probability

The app therefore does not show the raw tree output. It shows the raw output passed through a
calibration layer fitted on real balloons, with the ranking left exactly as it was.

| | |
|---|---|
| Method | Platt scaling: `p = 1 / (1 + exp(-(a*z + b)))` on the model logit `z` |
| Fitted parameters | a = 0.7686, b = -2.2911 |
| Fitted on | 1,268 measured launches up to 2021 (22 events) |
| Checked on | 545 measured launches from 2022 onward (8 events, base rate 1.47%) - never seen by the fit |
| Mean probability, before | 6.25% |
| Mean probability, after | 1.19% against a true 1.47% |
| Brier score, before | 0.0199 |
| Brier score, after | 0.0142 |
| Alert threshold after calibration | 7.14% - precision 50%, recall 12% |

Why Platt scaling and not isotonic regression: the calibration set has 22 positive
cases. Isotonic regression fits a free step function to the data and needs a few hundred positives
before the steps mean anything; with this many it would draw a step through individual launches.
Platt has two parameters and cannot do that. The cost is that it can only correct a monotone
squeeze of the logit, which is what the miss here looks like.

Why the fit and the check are different launches: fitting and evaluating on the same rows would
report the fit, not the calibration. The split is by date, not random, so no launch informs both.

The threshold moved with the calibration, from 10.9% on the raw output to 7.14% on the
calibrated one, and the precision and recall above are recomputed at the new one. The app marks
that line on its gauge, and it is the same line every mode is compared against.

The honest remainder, and it is the part worth keeping:

- **The Brier score carries almost no skill.** 0.0142 after calibration against
  0.0145 for the naive model that always predicts the base rate. So the probabilities
  are honest in level but they do not beat a constant in squared error. What the model has is
  ranking - it puts events above non-events, at ROC AUC 0.779 - not a better guess of
  the absolute chance for a given sounding.
- **The alert line is unstable.** It is chosen by F1 on the 1,268 launches up to 2021
  (22 events), and on the 545 launches from 2022 onward it flags
  2 of them, catching 1 of the 8 events with
  1 false alarms. With this few events the line moves by several percentage points
  between data revisions; the app shows the line and the counts next to it rather than the
  probability alone.
- **A year can be missing and nothing complains.** The 2019 wind field failed to download on the
  first pass, and the builder silently produced no 2019 rows: 6,728 training rows instead of
  7,458. The gap was found in a coverage-by-year printout, not by an error. Every stage now
  prints its row count per year.

## The label

**An event is 20 mm or more of rain in any 6-hour window that starts between the sounding
time and 18 hours after it**, so the event completes within 24 hours of launch.

Why 20 mm:

| Threshold | Positive profiles | Base rate |
|---|---|---|
| 35 mm | 29 | 0.39% |
| 30 mm | 51 | 0.68% |
| 25 mm | 112 | 1.50% |
| 20 mm | 193 | 2.59% | **<- used**
| 16.3 mm | 342 | 4.59% |

The threshold sits at the point where there are still enough positive cases to measure
something. At 35 mm there are 29 positives in the whole record, which cannot support a
time-based evaluation; at the 99th percentile (16.3 mm) the event is no longer extreme in any
useful sense. 20 mm is roughly the top 2.6% of profiles and equals 80 mm/day if sustained,
which is above IMD's own "heavy rain" daily class.

IMD and the press do not share one definition of a cloudburst, and neither matches this one.
This is a proxy, calibrated to what the data can resolve.

---

## The features

Every index is computed from the profile by `scripts/thermo.py`, with the formula named in the
code and in the table below. Nothing is taken from a pre-computed product.

| Feature | What it is | Formula / definition |
|---|---|---|
| `cape_sb` | surface-based CAPE | `Rd * integral (Tv_parcel - Tv_env) d(ln p)` over positive layers, J/kg |
| `cin_sb` | surface-based CIN | same integral over negative layers below the LFC, J/kg |
| `cape_ml` | mixed-layer CAPE | parcel from the pressure-weighted mean T and Td of the lowest 100 hPa |
| `cape_mu`, `cin_mu` | most-unstable CAPE/CIN | max over parcels launched in the lowest 300 hPa |
| `lifted_index` | lifted index | `T500_env - T500_parcel`, K |
| `k_index` | K index | `(T850 - T500) + Td850 - (T700 - Td700)` |
| `total_totals` | total totals | `T850 + Td850 - 2*T500` |
| `sweat` | SWEAT index | `12*Td850 + 20*(TT-49) + 2*f850 + f500 + 125*(sin(dir500-dir850)+0.2)`, with the standard clamps |
| `showalter` | Showalter index | 850 hPa parcel lifted to 500 hPa, `T500 - T500_parcel` |
| `precipitable_water` | precipitable water | `sum(q * dp / g)`, mm |
| `lapse_850_500`, `lapse_700_500`, `lapse_sfc_700` | lapse rates | `dT/dz` over the layer, K/km |
| `shear_0_6km`, `shear_0_3km` | bulk wind shear | vector difference between the surface and the height, m/s |
| `freezing_level` | 0 C height | linear interpolation between the bracketing levels, m |
| `t500`, `t850`, `td850`, `t700` | level temperature and dewpoint | interpolated in log p, C |
| `dd_700`, `dd_850` | dewpoint depression | `T - Td`, K |
| `rh_sfc`, `mixr_sfc` | surface humidity | Bolton (1980) saturation vapour pressure |
| `wind850`, `wind500`, `dir850`, `dir500` | winds | interpolated in log p |
| `month_sin`, `month_cos`, `is_00z` | season and launch time | sine/cosine of month; 00Z indicator |

**Precipitable water is computed over the humid layers only.** R1 carries relative humidity on
8 pressure levels, so PW is integrated from 1000 hPa up to the highest level that actually has
humidity (300 hPa in every row used here), and the top level used is recorded per row as `pw_top_pressure`
(not a model input, just kept for inspection). A full sounding integrates to the top of the column; this one stops at
300 hPa, so the value is systematically lower than a radiosonde's PW. That is a limitation of the
source, not a bug in the integration: the same rule is applied to every profile, so the feature is
comparable across rows even though its absolute scale is not comparable with an archive PW.

Supporting thermodynamics: saturation vapour pressure from Bolton (1980) eq. 10, LCL
temperature from Bolton eq. 15, the pseudoadiabatic lapse rate integrated in log pressure with
120 steps, and CAPE integrated in log pressure with a virtual-temperature correction and a
parcel mixing ratio that is fixed below the LCL and saturated above it.

**The indices are validated against the archive's own numbers.** On the 2018-08-15 12Z
sounding, UWyo publishes K index 37.5 and total totals 41.2; this code computes 37.5 and 41.2.
Showalter is 0.3 against 0.16, SWEAT 246.2 against 252.9. CAPE is the one that differs
materially: UWyo's most-unstable CAPE is 121 J/kg and this code gets 579 J/kg on the same
profile, because in a near-neutral tropical profile a parcel that is one degree warmer at
500 hPa produces several times the CAPE. The same implementation is used for every sounding,
so the feature is internally consistent, but its absolute scale should not be compared with
another implementation's.

---

## Cleaning, and what was removed

`scripts/clean_soundings.py` is a separate stage. It is the only place cleaning happens;
nothing is edited by hand, and every exclusion is counted in `data/clean/drop_ledger.json`.

Rules applied, in order:

1. A record whose header does not carry `station=43371` is dropped and the file deleted so it
   is re-fetched.
2. Individual impossible levels are removed: non-positive pressure, temperature outside
   -95 to +55 C. A level whose dewpoint exceeds its temperature by more than 1 C keeps the
   temperature and drops the humidity rather than the level.
3. Duplicate pressures within a profile keep the first after sorting by descending pressure.
4. Fewer than 8 levels, or fewer than 6 levels with a temperature: dropped.
5. Surface pressure outside 900-1025 hPa: dropped.
6. Missing surface temperature or dewpoint: dropped.
7. A profile that does not reach 400 hPa: dropped as too shallow to compute a lifted index.
8. Launch hours other than 00, 11, 12 and 23 UTC: dropped as off-schedule.
9. Two records for the same timestamp: the one with more temperature levels is kept.

What that removed:

| Reason | Records |
|---|---|
| profile too shallow | 57 |
| too few levels | 6 |
| off schedule launch hour | 5 |
| **kept** | **1956** |

Coverage by year, and by launch hour:

| Year | Profiles | Positive |
|---|---|---|
| 2016 | 732 | 10 |
| 2017 | 730 | 21 |
| 2018 | 730 | 13 |
| 2019 | 730 | 21 |
| 2020 | 732 | 8 |
| 2021 | 730 | 32 |
| 2022 | 730 | 30 |
| 2023 | 730 | 23 |
| 2024 | 732 | 27 |
| 2025 | 730 | 8 |
| 2026 | 152 | 0 |
| **total** | **7458** | **193** |

Launch hours: 00Z and 12Z only; the reanalysis is available four times daily. The archive holds 3,212 reports for this station; 2024 were downloaded and 1956 survived cleaning. The rest were not retrievable in the time available because the archive rate-limits this client with a timed cooldown; `python3 scripts/fetch_uwyo.py polite` resumes the pull and never re-requests a record it already holds. The 23Z reports are evening launches filed under a 23Z header rather than 12Z in 2022-2025.

---

## The model

Two models are compared, both on the same features:

- **L2 logistic regression** on standardised features (`C=0.3`) - the interpretable baseline.
- **Gradient boosted trees** (`n_estimators=250`, `learning_rate=0.03`, `max_depth=2`,
  `subsample=0.8`, `min_samples_leaf=12`, `random_state=7`) - the stronger learner.

**The evaluation is forward-chaining, not a single split.** With only 193 positive cases
in eleven years, a single train/test cut put six positives in the test block, which is too few
to estimate anything. Instead the model is trained on everything up to a year and asked to
predict the next block, walking forward:

| Fold | Trained through | Tested on | Test rows | Test positives |
|---|---|---|---|---|
| Fold | Trained through | Tested on | Test rows | Test positives |
|---|---|---|---|---|
| 1 | 2020 | 2021 | 730 | 32 |
| 2 | 2021 | 2022 | 730 | 30 |
| 3 | 2022 | 2023 | 730 | 23 |
| 4 | 2023 | 2024, 2025, 2026 | 1614 | 35 |

Predictions from the four folds are pooled, and every headline number is computed on that
pooled set. The threshold is chosen there too, by maximising F1.

### Results

| Metric | Logistic regression | Gradient boosted trees |
|---|---|---|
| Pooled ROC AUC | 0.767 (95% CI 0.73-0.80) | 0.761 (95% CI 0.72-0.81) |
| Average precision | 0.145 | 0.184 |
| Brier score | 0.0294 | 0.0288 |
| Base rate | 0.032 | 0.032 |
| Threshold (chosen by F1) | 15.5% | 10.9% |
| Precision at threshold | 19% | 18% |
| Recall at threshold | 26% | 32% |
| F1 | 0.22 | 0.23 |

The confusion matrix at the chosen operating point:

At 10.9% probability: **39 true positives**, 178 false alarms, 81 misses, 3506 correct negatives, out of 3804 pooled out-of-sample soundings. In plain terms, of every 100 alerts roughly 18 were followed by an event, and the model caught 32% of the events that happened.

Curves, computed on the pooled out-of-sample predictions:

![ROC](docs/figs/roc_gbdt.png)
![Precision-recall](docs/figs/pr_gbdt.png)
![Calibration](docs/figs/cal_gbdt.png)

**The logistic regression wins, and that is reported rather than buried.** On 3804
pooled out-of-sample soundings it reaches ROC AUC 0.77 against 0.76 for the boosted
trees, and average precision 0.145 against 0.184. With 120 positives the
confidence interval on the AUC is wide (0.73-0.80), so the honest reading is: better than
chance, probably usefully so, not established.

**Single-split sensitivity check.** Train on everything before 2022, test on 2022 onward:
not available in this run - the single split is recomputed by `scripts/train.py --single-split` and reported here when present.

### What the model leans on

The eight largest contributors, in order: precipitable water (0.22), 850 hPa wind direction (0.15), 850 hPa wind speed (0.15), SWEAT index (0.07), Showalter index (0.05), 850 hPa dewpoint (0.04), 700-500 hPa lapse rate (0.04), 500 hPa temperature (0.03). For the logistic regression these are absolute standardised coefficients, so they are comparable with each other but do not describe direction.

---

## What is weak about this model

This is the section a reader should trust least readily and read first.

1. **The label is a proxy.** 20 mm in six hours is not a cloudburst. A model that predicts it
   well would still not predict a cloudburst.
2. **The rainfall is a reanalysis grid cell.** ERA5 smooths convective cells, so the training
   labels are a smoothed version of reality. Real point rainfall is burstier than what the
   model was taught.
3. **193 positives is a small number.** The confidence intervals say so. Any claim about
   a single threshold's precision or recall is fragile.
4. **Coverage is uneven.** 1956 of the archive's 3,212 reports are in the model; 2017, 2021, 2024 and 2025 are thin in the archive itself.
5. **One point, one moment.** A sounding describes one column of air. Sea-breeze convergence
   lines, orographic lifting over the Western Ghats, and systems tens of kilometres away are
   invisible to it. Storms that miss the column flood the city and score low.
6. **Launch hours are not uniform.** 00Z dominates. The model sees far more midnight soundings
   than noon ones, and the `is_00z` feature absorbs some of that rather than solving it.
7. **CAPE differs from the archive's own value** by up to a factor of a few in near-neutral
   profiles, as described above.
8. **No operational use.** Not for warnings, not for evacuation, not for anything where being
   wrong costs someone something.

---

## Reproducing it from scratch

Requirements: Python 3.10, `numpy`, `pandas`, `scikit-learn`, `matplotlib`. Versions used to
produce the numbers in this README are pinned in `requirements.txt`. Everything is seeded
(`random_state=7` in the model, a fixed hash order in the fetcher), so a rerun lands on the
same numbers.

```bash
git clone https://github.com/vio137/cloudburst-tvm
cd cloudburst-tvm
python3 -m pip install -r requirements.txt

# 1. List every available sounding for the station (11 requests, ~1 min)
python3 scripts/fetch_uwyo.py inventory

# 2. Download the soundings. Resumable: already-cached records are never re-requested.
#    Polite mode: one request at a time, 1.5 s apart, exponential backoff on 429/503.
#    Takes 45-90 minutes for the full archive because the server rate-limits.
python3 scripts/fetch_uwyo.py polite

# 3. Clean, with a drop ledger
python3 scripts/clean_soundings.py      # -> data/clean/profiles.jsonl, drop_ledger.json

# 4. Build features and the label
python3 scripts/build_features.py       # -> data/features.csv

# 5. Train, evaluate, export
python3 scripts/train.py                # -> models/model.json, models/metrics.json, docs/figs/
```

What each step should produce:

| Step | Output | Expected |
|---|---|---|
| `inventory` | `data/raw/sounding_list.txt` | 3,212 lines |
| `polite` | `data/raw/uwyo_cache/*.txt` | one file per sounding; a partial run is a random sample |
| `clean_soundings.py` | `data/clean/profiles.jsonl` | 1956 profiles kept from 2024 files |
| `build_features.py` | `data/features.csv` | 7,458 rows, 193 positives, base rate 2.59% |
| `train.py` | `models/model.json` | pooled AUC in the 0.70-0.85 range |

`data/features.csv` is committed, so the training table can be inspected without running
anything. The raw UWyo cache is not committed - it is a few thousand small files and step 2
rebuilds it - and neither is the 92 MB IGRA2 archive used for the comparison in
[docs/data-sources.md](docs/data-sources.md).

### The app

```bash
cd docs && python3 -m http.server 8000   # then open http://localhost:8000
```

The app has no build step and no dependencies. `docs/model.json` is the exported model;
`docs/thermo.js` is a direct port of `scripts/thermo.py` and computes the indices from a
pasted sounding in the browser. The two implementations are checked against each other: on
five real soundings every index agreed to 0.000 absolute difference.

---

## Repository layout

```
scripts/    fetch_uwyo.py, igra.py, clean_soundings.py, build_features.py, thermo.py,
            train.py, render_docs.py, build_site.py, check_thermo.py, make_shots.py,
            measure_rate.py
data/       raw/ (cached source data), clean/ (profiles + drop ledger), features.csv
models/     model.json (exported, browser-ready), metrics.json
docs/       the web app (index.html, app.js, thermo.js, style.css, model.json), plus
            data-sources.md, walkthrough-model.md, walkthrough-app.md, figs/, shots/
```

## Using the app

The app has three ways in, and they are not interchangeable:

| Mode | What it scores | What it tells you |
|---|---|---|
| A date in the record | a reanalysis profile from the record | the model's probability next to what actually happened, including whether it was a hit, a miss or a false alarm |
| A future date | a profile built from the Open-Meteo forecast for the station point | a forecast-based probability, labelled as such on the result, capped at the 16-day forecast horizon |
| A pasted sounding | any profile you paste | the probability for that profile, with the indices computed in the browser |

`docs/record.json` carries every scored launch (7,458 rows, 405 kB) so a date can be
answered without a network call. The forecast mode is the only part of the page that talks to
anything, and it calls Open-Meteo directly from the browser.

## Walkthroughs

- [How the model was built](docs/walkthrough-model.md) - every step, with the command and its
  real output.
- [How the app was built](docs/walkthrough-app.md) - the export format, the browser
  inference path, and the validation that the two implementations agree.

## Licence and attribution

Code MIT. Sounding data: University of Wyoming, Department of Atmospheric Science. Rainfall:
Open-Meteo, derived from ERA5 (Copernicus Climate Change Service). Neither archive endorses
this work.
