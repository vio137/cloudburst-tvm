# How the web app was made

The app is a static page. There is no backend, no build step and no dependency: `docs/`
contains an `index.html`, two JavaScript files, a stylesheet, the exported model and three
figures. GitHub Pages serves that directory directly.

The interesting part is not the layout, it is how a scikit-learn model ends up running in a
browser and how the page knows what the model is looking at.

---

## Step 1 - Export the model in a form a browser can evaluate

`scripts/train.py` writes `models/model.json`. For a logistic regression that is the entire
model in plain numbers:

```json
{
 "kind": "logistic",
 "features": ["cape_sb", "cin_sb", "cape_ml", ...],
 "mean":  [...],
 "scale": [...],
 "coef":  [...],
 "intercept": -3.92,
 "threshold": 0.0327,
 "feature_medians": {...},
 "metrics": {...}
}
```

![Exported model](shots/06-model.png)

The page evaluates it in four lines:

```js
let z = MODEL.intercept;
for (let i = 0; i < f.length; i++)
  z += MODEL.coef[i] * ((val(x, f[i]) - MODEL.mean[i]) / MODEL.scale[i]);
return 1 / (1 + Math.exp(-z));
```

If the boosted trees had won, the same file would carry `kind: "gbdt"` with the trees as
arrays of feature indices, thresholds, children and leaf values, and the page would walk them.
That path is implemented in `docs/app.js` and was exercised during development; the logistic
regression simply won on the pooled evaluation, so that is what ships.

---

## Step 2 - Port the thermodynamics, then prove the port is exact

The app accepts a pasted sounding, which means it has to compute CAPE, the lifted index and
the rest in the browser. `docs/thermo.js` is a direct port of `scripts/thermo.py` - same
functions, same order, same clamps.

A port that is "close enough" is not good enough when the numbers are the product, so the two
implementations are checked against each other on real soundings:

```bash
python3 scripts/check_thermo.py
```

![Thermodynamics check](shots/07-thermo-check.png)

Captured output:

```
feature                max abs diff
cape_sb                       0.000
cin_sb                        0.000
...
precipitable_water            0.000
largest absolute difference: 0.000000
```

Six real soundings, sixteen indices, no difference at all. The check exits non-zero if any
feature disagrees by more than 0.01, so it can be wired into a build later.

---

## Step 3 - Explain the number, don't just print it

The page shows what moved the prediction. For each feature it re-runs the model with that one
input set to the training median and reports the difference in percentage points. That works
identically for the logistic regression and for a tree ensemble, needs no library, and is
honest about what it is: a one-at-a-time sensitivity, not a causal decomposition.

---

## Step 4 - Serve it and check it actually loads

```bash
cd docs && python3 -m http.server 8000
```

![Serve](shots/08-serve.png)

The captured check fetches `index.html` and `model.json` over HTTP and reports the status, the
title and the model size, so a broken relative path fails loudly rather than silently showing
an empty page.

---

## Step 5 - The live page

Served from GitHub Pages at **https://vio137.github.io/cloudburst-tvm/**, with the Pages source
set to the `main` branch, `/docs` folder, created through the Pages API:

```bash
curl -X POST -H "Authorization: token $TOKEN" \
  https://api.github.com/repos/vio137/cloudburst-tvm/pages \
  -d '{"source":{"branch":"main","path":"/docs"}}'
```

![The app, loaded](shots/09-app-loaded.png)

Loading the page gives the empty state: the model's measured performance, the data range it was
trained on, and a plain statement of what the probability does and does not mean.

![A real sounding, predicted](shots/10-app-prediction.png)

Pressing **Load a real sounding** fills the box with the 2018-10-07 00Z launch - a real record
from the dataset, and one the label marks as an event, so the demo is not a null case. The page
parses it, computes the indices in the browser, and returns a probability with the drivers that
pushed it up or down.

![On a phone](shots/11-app-mobile.png)

The layout is single-column below 820 px, so the same page works on a phone.

---

## What the page deliberately does not do

- It does not call a server. Everything above happens in the tab.
- It does not hide the model's weakness: the measured metrics, the base rate and the training
  range are on the page, next to the prediction.
- It does not call the output a cloudburst probability. It says extreme-rain probability and
  states the definition underneath.
