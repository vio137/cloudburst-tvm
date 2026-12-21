# How the model was built, step by step

Every step below has the same shape: **what** was run, **why** that and not the alternative, with
the number that decided it, and **proof** - the real output of the real run.

**About the images.** The build machine is headless, so there is no terminal to screen-grab. Each
image is a rendering of the exact bytes the command printed during this build, stored in
`docs/shots/captured.json` at the moment it ran, by `scripts/make_shots.py`. They are records of
real output, not mock-ups, but they are renderings and this note says so. The captures of the
running app in [walkthrough-app.md](walkthrough-app.md) are real browser screenshots.

Run order matters: each step consumes the previous step's output. All commands are run from the
repository root.

**One fact that governs everything below.** The model is trained on **reanalysis profiles**, not
on measured soundings. Real balloon launches are used only as the independent check and as the
calibration set. Step 2 explains why that changed, because the first build did the opposite.

---

## Step 1 - Refuse any station except 43371

**What.** Every cached sounding file is audited for its station header, and then a fabricated
record from station 72672 is fed to the reader to show it is refused rather than merely absent.

```bash
python3 scripts/check_station.py
```

![Station audit](shots/station.png)

```
cached sounding files: 2,024
  header carries station=43371: 2,024
  anything else: 0

guard: refused a station=72672 record -> ValueError(wrong station)
```

**Why.** The original request named 72672, which is Riverton, Wyoming - a different continent.
A silent wrong-station join would produce a model that looks fine and means nothing, and it would
be invisible in every metric. The guard is in `read_raw()`, the one function every path goes
through, so it fails loudly at the first record rather than at the end of a training run. The
audit is separate from the guard because a guard proves what is refused, not what was accepted.

**The alternative rejected.** Checking station numbers once by eye at download time. It costs
nothing and proves nothing: a single re-fetch with a wrong URL would pass unnoticed. The guard
costs one `if` and one line of output per record.

---

## Step 2 - Get profiles from R1, because the balloon archive cannot be pulled in full

**What.** NCEP/NCAR Reanalysis 1 pressure-level fields are fetched from NOAA PSL over OPeNDAP
ascii, one file per variable-year, at the grid cell containing the station (7.5 N, 77.5 E).

```bash
python3 scripts/fetch_psl.py 2024
```

![Fetching R1](shots/psl.png)

```
2024 air   cached
2024 rhum  cached
2024 hgt   cached
2024 uwnd  cached
2024 vwnd  cached
```

**Why this source, in the order the alternatives were killed:**

| Route | What happened | Verdict |
|---|---|---|
| Wyoming archive, one launch per request | 3,212 launches listed in the inventory, 2,024 retrieved before the server began answering `You are making too many requests, try again in N seconds`, with a cooldown longer than a single command run | Cannot reach complete coverage; usable only as an independent check |
| Wyoming range/bulk endpoints | `/cgi-bin/sounding` and `/cgi-bin/bufrraob.py` both return 404; only `/wsgi/sounding` survives | Closed |
| IGRA2 (NOAA's global radiosonde archive) | Has 43371 from 1973, but for this station **zero dewpoints in 674,212 levels** - verified by hand against a UWyo sounding for 2016-02-03 00Z | No humidity means no CAPE, no PW, no K index: useless as a training set |
| Open-Meteo ERA5 archive | Returns null for every pressure-level variable under all models tried | Closed |
| Open-Meteo previous-runs | Serves pressure levels, but only from 2021 | Five years, not ten |
| Copernicus CDS (real ERA5) | Would work, but requires an account tied to a person's email and an explicit yes | Not taken on the user's behalf |
| **NOAA PSL, NCEP/NCAR R1** | Public, no account, no key, no rate limit that matters; one OPeNDAP request per variable-year; 1948 to the present | **Used** |

The cost of that choice is stated where it bites: a 2.5 degree grid rather than a point, 17
pressure levels rather than the ~90 a real sounding carries, humidity on 8 levels only (Step 4),
and a record that stops in March 2026 (README, "Why the record ends on 17 March 2026").

**Why the training data and the check data are different sources.** Training on the same balloons
that are used to check the model would make the check a memory test. Profiles train; balloons
judge. That is also why the headline result is the transfer between the two, in Step 8.

---

## Step 3 - Build 32 features from each profile

**What.** Each profile becomes one row: 32 convective indices plus two seasonal fields and a
launch-hour flag, then joined to the rainfall label.

```bash
python3 scripts/build_features_psl.py
```

![Building features](shots/features.png)

```
2016: 732 profiles
2017: 730 profiles
...
2026: 152 profiles
{
  "rows": 7458,
  "positives": 193,
  "base_rate": 0.025878251541968357,
  "from": "2016-01-01 00:00:00+00:00",
  "to": "2026-03-17 12:00:00+00:00"
}
```

The row count per year is printed on purpose. It is how the missing 2019 was caught: the wind
field for that year had never downloaded, so the builder produced 730 rows fewer than it should
have and said nothing. 6,728 rows became 7,458 once it was refetched.

**What the indices are.** Standard convective parameters, each computed in `scripts/thermo.py`:
surface, mixed-layer and most-unstable CAPE and CIN; lifted index; K index; total totals; SWEAT;
Showalter; precipitable water; three lapse rates; 0-6 km and 0-3 km bulk shear; freezing level;
temperatures and dewpoints at 500, 850 and 700 hPa; dewpoint depressions; surface humidity;
850 and 500 hPa winds; month sine and cosine; and a 00Z flag. The full table with formulas is in
the README under "The features".

**Why these and not a learned representation.** With 193 positive cases, a model that has to learn
its own features from raw levels has nothing to learn from. The indices encode forty years of
published convective-meteorology reasoning at a fixed cost of zero parameters. The price is that
they inherit the assumptions of that literature, including its mid-latitude bias.

**Why the indices can be trusted to be the same in both languages.** The same implementation is
used for every row, and it is validated against the archive's own published numbers: on the
2018-08-15 12Z sounding UWyo publishes K index 37.5 and total totals 41.2, and this code computes
37.5 and 41.2. Showalter is 0.3 against 0.16 and SWEAT 246.2 against 252.9, small differences
from the parcel path. CAPE differs materially (579 J/kg against UWyo's 121 J/kg for
most-unstable), because in a near-neutral tropical profile a parcel one degree warmer at 500 hPa
produces several times the CAPE. That is why the app never compares its CAPE with another site's.

---

## Step 4 - Precipitable water is integrated over 8 humid levels, and the top level is recorded

**What.** R1 carries relative humidity on 8 pressure levels: 1000, 925, 850, 700, 600, 500, 400
and 300 hPa. Precipitable water is integrated from the surface up to the highest level that
actually has humidity, and the pressure of that top level is stored per row as
`pw_top_pressure`.

**Why it is done this way.** The alternative was to zero-fill humidity above 300 hPa and integrate
to the top of the profile. That invents dry air where the source has no data and makes PW a
function of the fill value rather than of the atmosphere. Dropping PW entirely would lose the
single most important feature in the model (importance 0.219, more than the next two combined).
Integrating over the humid layers keeps a real quantity, identical in construction for every row,
and records the limitation in the data instead of hiding it.

**What that costs.** A real sounding's PW integrates to the top of the column, so this value is
systematically lower than an archive PW for the same air. It is comparable across rows, not
comparable with a radiosonde's number. This is a property of the source, not a bug in the
integration.

**Why the top level is a column and not a comment.** If PSL ever extends the humidity field
upward, PW changes meaning overnight. With `pw_top_pressure` in the row, that shows up as a step
in one column rather than as a silent change in the feature.

---

## Step 5 - Label every profile against measured rainfall

**What.** An event is **20 mm or more of rain in any 6-hour window starting between the profile
time and 18 hours after it**, so the event completes within 24 hours. Rainfall comes from the
Open-Meteo ERA5 archive at 8.4833 N, 76.95 E, hourly from 2016-01-01 to 2026-12-20 with no gaps.

```bash
python3 -c "import pandas as pd; d=pd.read_csv('data/features_psl.csv'); ..."
```

![Label sensitivity](shots/label.png)

```
rows 7458
 35.0 mm  positives    29  base rate  0.39%
 30.0 mm  positives    51  base rate  0.68%
 25.0 mm  positives   112  base rate  1.50%
 20.0 mm  positives   193  base rate  2.59%
 16.3 mm  positives   342  base rate  4.59%
```

**Why 20 mm.** The threshold sits where there are still enough positive cases to evaluate
something. At 35 mm there are 29 positives in ten years, which cannot support a time-based
evaluation: a forward-chaining fold would test on four or five events. At the 99th percentile
(16.3 mm) the event stops being extreme in any useful sense. 20 mm is roughly the top 2.6% of
profiles and equals 80 mm/day if sustained.

**Why this is not "a cloudburst".** The India Meteorological Department defines a cloudburst as
100 mm in one hour. This rainfall dataset's largest hourly total in eleven years is 27.8 mm, so
that definition would produce exactly zero positive cases. The label is a proxy for the extreme
end of what the data can resolve, and the app says so in its own words rather than relying on the
reader to notice.

**Why the window starts at the profile and runs 18 hours.** Rain before the launch cannot be
predicted by it. Ending the window at +18 h rather than +24 h means every event is complete
within 24 hours of the sounding, so no label looks at rain the model would not have had time to
see.

---

## Step 6 - Train with forward-chaining folds, not a random split

**What.** Four expanding-window folds, each training on all complete years before a test year:

```bash
python3 scripts/train_psl.py
```

![Training](shots/train.png)

```
train frame: 7458 rows, 193 positives, 0.0259 base rate
  fold <= 2020 test [2021]: 3654/73 -> 730/32
  fold <= 2021 test [2022]: 4384/105 -> 730/30
  fold <= 2022 test [2023]: 5114/135 -> 730/23
  fold <= 2023 test [2024, 2025, 2026]: 5844/158 -> 1614/35
```

**Why forward chaining.** A random split lets the model see 2024 while being tested on 2019, and
weather is not exchangeable across years: the same monsoon season produces adjacent profiles that
are nearly identical. A random split would put near-duplicates on both sides and report a score
that cannot be reproduced on a future day. Forward chaining asks the only question that matters
for a forecasting model: trained on the past, how does it do on the next year?

**Why the last fold covers three years.** 2024, 2025 and 2026 are pooled into one test block
because, split individually, each would have too few positives to say anything. The cost is that
the last block is larger and its base rate differs slightly from the others.

**Why a gradient-boosted tree and not logistic regression.** Both were trained on identical folds
and features:

| Pooled out-of-sample | Logistic | GBDT |
|---|---|---|
| ROC AUC | 0.767 | 0.761 |
| Average precision | 0.145 | **0.184** |
| Brier | 0.0294 | 0.0288 |
| Recall at its own threshold | 26% | **33%** |

Logistic wins AUC by 0.006, which is inside the noise. GBDT wins average precision by 0.039, and
average precision is the metric that matters when the event is rare: it says how much of the top
of the ranked list is real. GBDT ships. Its cost is that it cannot be read as a formula, which is
why the app reports feature importance and per-row drivers instead.

---

## Step 7 - Calibrate the probability on real balloons, and check the calibration on balloons it never saw

**What.** The tree's logit is passed through a Platt scale fitted on measured launches:

```bash
python3 -c "import json; print(json.dumps(json.load(open('models/metrics.json'))['calibration'], indent=2))"
```

![Calibration](shots/calibration.png)

```
"platt_a": 0.7686, "platt_b": -2.2911,
"fit_on": {"n": 1268, "positives": 22},
"threshold_chosen_on": "the fit half, by F1, so the eval numbers below are not tuned",
"evaluated_on": {"n": 545, "positives": 8, "base_rate": 0.01468},
"before": {"mean_predicted": 0.06251, "brier": 0.019862},
"after":  {"mean_predicted": 0.011906, "brier": 0.014163,
           "threshold": 0.071387, "precision": 0.5, "recall": 0.125,
           "confusion": {"tn": 536, "fp": 1, "fn": 7, "tp": 1}}
```

**Why calibrate at all.** The raw model was over-confident by a factor of four on real balloons:
mean predicted 6.25% against a true 1.47%. A number that is wrong by a fixed factor is worse than
no number, because it invites decisions.

**Why Platt and not isotonic.** The fit set has 22 positives. Isotonic regression fits a free step
function and would draw a step through individual launches at that sample size; Platt has two
parameters and cannot. The cost is that Platt can only apply a monotone squeeze of the logit,
which happens to be exactly the miss observed.

**Why the fit and the check are different launches.** Fitting and reporting on the same rows
reports the fit, not the calibration. The split is by date (up to 2021 fits, 2022 onward checks),
so no launch informs both, and the evaluation threshold is chosen on the fit half so that the reported
precision and recall are not tuned to the eight events they are measured on.

**What the numbers mean, including the part that is not flattering.** The level is now right
(1.19% shown against 1.47% true). The Brier score is 0.0142 against **0.0145 for the naive model
that always predicts the base rate** - so the probabilities are honest but carry almost no skill
in squared error. What the model has is ranking. At the chosen line it flags 2 of 545 launches and
catches 1 of the 8 events; with eight events that line is unstable between data revisions, and
the app shows the line and its counts rather than the probability alone.

---

## Step 8 - Export it, then prove the browser computes the same thing

**What.** The model is exported as JSON the browser can walk, and two checks compare the browser
against Python.

```bash
python3 -c "import json; m=json.load(open('models/model.json')); ..."
```

![Exported model](shots/export.png)

```
kind: gbdt
trees: 250
features: 32
raw threshold: 0.1089
trained: Jan 2016 to Mar 2026 on 7458 profiles
measured check: {'n': 1813, 'positives': 30, 'roc_auc': 0.7793, 'average_precision': 0.0652}
calibration: {'platt_a': 0.7686, 'platt_b': -2.2911, 'threshold': 0.0714, ...}
```

The two checks, and what each covers, are in [walkthrough-app.md](walkthrough-app.md) (Steps 3 and
4): the thermodynamics port agrees to 0.000000 on 16 indices over 6 soundings, and the tree walk
plus calibration agree to 0.00e+00 on a real row.

**Why export trees rather than retrain in the browser.** Retraining in the browser would mean
shipping scikit-learn's logic and the training data. Exporting 250 trees as flat node arrays is
136 kB, needs no library, and is the same arithmetic on both sides, which is what makes the
equality check meaningful.

---

## The result that matters: does a model built on reanalysis transfer to real balloons?

The model never saw a measured sounding. It is asked to score 1,813 of them.

| | Training profiles (R1) | Measured soundings (UWyo) |
|---|---|---|
| Rows | 7,458 | 1,813 |
| Positive cases | 193 | 30 |
| Base rate | 2.59% | 1.65% |
| ROC AUC | 0.761 (95% CI 0.72-0.81) | **0.779 (95% CI 0.70-0.85)** |
| Average precision | 0.184 | 0.065 |
| Mean predicted probability | - | 8.37% raw, 1.19% calibrated |
| True rate | - | 1.47% |

**The ranking transfers.** 0.779 on real balloons against 0.761 on the profiles it learned from:
the ordering survives the change of instrument, grid and era.

**The level does not, until it is calibrated.** The raw model says 8.37% where the truth is 1.65%;
after the Platt scale it says 1.19% where the truth is 1.47%. And the calibrated Brier score still
sits on the base rate, so the honest summary is: this ranks soundings usefully and does not
predict the absolute chance of rain better than the climatological average.

**Why that is still worth having.** A ranking that transfers is what a screening tool needs: it
says which soundings to look at, not what will happen. Everything the app displays is built around
that distinction.

---

## What this build does not establish

- It does not predict cloudbursts as IMD defines them. It ranks the risk of 20 mm in 6 hours.
- It does not establish an operating point. Eight events in the check set cannot pin one.
- It does not cover the nine months after 17 March 2026: the source stops there.
- It does not say anything about a point location. A 2.5 degree grid cell is roughly 275 km
  across; the station sits inside one cell, and the cell's rainfall is not the city's.
- It does not compare against a published cloudburst model, because no published model exists for
  this station at this resolution to compare against.

---

## Reproducing it

```bash
python3 scripts/fetch_psl.py            # every year, ~55 OPeNDAP requests, cacheable
python3 scripts/build_features_psl.py   # -> data/features_psl.csv
python3 scripts/train_psl.py            # -> models/model.json, models/metrics.json, docs/figs/
python3 scripts/build_site.py           # -> docs/model.json, docs/record.json
python3 scripts/render_docs.py          # -> README.md
python3 scripts/check_thermo.py         # browser port vs Python, must print 0.000000
python3 scripts/check_export.py         # browser tree walk vs Python, must print 0.00e+00
```

The measured-sounding side (`fetch_uwyo.py`, `clean_soundings.py`, `build_features.py`) is kept
because the transfer check depends on it, and `check_station.py` audits what it produced.
