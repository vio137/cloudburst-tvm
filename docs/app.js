/* Extreme-rain predictor: loads the exported model, runs it in the browser,
 * and explains the number by re-running the model with one input at a time
 * set to its training median. */
let MODEL = null;
let STATE = null;

const NICE = {
  cape_sb: "surface CAPE", cin_sb: "surface CIN", cape_ml: "mixed-layer CAPE",
  cape_mu: "most-unstable CAPE", cin_mu: "most-unstable CIN",
  lifted_index: "lifted index", k_index: "K index", total_totals: "total totals",
  sweat: "SWEAT index", showalter: "Showalter index",
  precipitable_water: "precipitable water", lapse_850_500: "850-500 hPa lapse rate",
  lapse_700_500: "700-500 hPa lapse rate", lapse_sfc_700: "surface-700 hPa lapse rate",
  shear_0_6km: "0-6 km shear", shear_0_3km: "0-3 km shear", freezing_level: "freezing level",
  t500: "500 hPa temperature", t850: "850 hPa temperature", td850: "850 hPa dewpoint",
  t700: "700 hPa temperature", dd_700: "700 hPa dewpoint depression",
  dd_850: "850 hPa dewpoint depression", rh_sfc: "surface relative humidity",
  mixr_sfc: "surface mixing ratio", wind850: "850 hPa wind speed",
  wind500: "500 hPa wind speed", dir850: "850 hPa wind direction",
  dir500: "500 hPa wind direction", month_sin: "season (sine)", month_cos: "season (cosine)",
  is_00z: "00Z launch"
};
const UNITS = {
  cape_sb: "J/kg", cin_sb: "J/kg", cape_ml: "J/kg", cape_mu: "J/kg", cin_mu: "J/kg",
  lifted_index: "K", k_index: "K", total_totals: "K", sweat: "", showalter: "K",
  precipitable_water: "mm", lapse_850_500: "K/km", lapse_700_500: "K/km",
  lapse_sfc_700: "K/km", shear_0_6km: "m/s", shear_0_3km: "m/s", freezing_level: "m",
  t500: "\u00b0C", t850: "\u00b0C", td850: "\u00b0C", t700: "\u00b0C", dd_700: "K", dd_850: "K",
  rh_sfc: "%", mixr_sfc: "g/kg", wind850: "m/s", wind500: "m/s",
  dir850: "\u00b0", dir500: "\u00b0", month_sin: "", month_cos: "", is_00z: ""
};
// inputs a person can sensibly set by hand
const MANUAL = ["cape_sb", "cin_sb", "cape_mu", "lifted_index", "k_index", "total_totals",
  "precipitable_water", "lapse_700_500", "shear_0_6km", "td850", "t500", "freezing_level", "dd_700"];

const EXAMPLE = `# 2018-10-07 00Z launch, Thiruvananthapuram (43371)
# pressure(hPa) height(m) temp(C) dewpoint(C)
   1000.0     64   24.8   24.1
    976.0    279   25.8   22.9
    925.0    751   22.8   20.1
    902.0    970   21.6   19.7
    898.0   1009   21.4   19.6
    860.0   1385   19.4   18.9
    850.0   1486   19.8   18.4
    832.0   1671   19.2   17.3
    820.0   1797   18.8   16.5
    766.0   2376   15.6   13.0
    734.0   2739   13.6   10.8
    719.0   2914   12.7    9.7
    710.0   3021   12.1    9.0
    700.0   3142   11.4    8.3
    682.0   3360   11.0    7.3
    676.0   3435   10.8    7.0
    640.0   3889    6.4    4.4
    638.0   3915    6.2    4.3
    533.0   5373   -2.1   -2.9
    511.0   5708   -3.7   -8.5
    500.0   5880   -5.1   -6.9
    497.0   5927   -5.3   -6.1
    492.0   6007   -5.1   -8.9
    480.0   6201   -6.1   -9.9
    473.0   6316   -6.7  -10.4
    464.0   6467   -7.5  -11.2
    460.0   6534   -7.9  -10.4
    453.0   6653   -8.7   -9.0
    450.0   6704   -9.0   -9.3
    409.0   7439  -13.3  -14.2
    400.0   7610  -14.3  -15.3
    388.0   7838  -15.7  -16.8
    379.0   8013  -16.9  -18.0
    368.0   8233  -18.2  -19.5
    361.0   8377  -19.2  -20.4
    359.0   8418  -19.4  -20.7
    355.0   8502  -19.9  -21.3
    345.0   8716  -21.3  -22.7
    337.0   8886  -22.6  -24.0
    325.0   9149  -24.5  -26.1
    318.0   9307  -25.7  -27.4
    311.0   9469  -26.9  -28.6
    300.0   9730  -28.9  -30.7
    282.0  10167  -32.6  -34.8
    278.0  10268  -33.5  -35.7
    277.0  10293  -33.7  -35.9
    270.0  10469  -35.3  -37.7
    263.0  10650  -36.8  -39.5
    250.0  11000  -39.9  -43.0
    233.0  11467  -44.0  -48.0
    217.0  11939  -48.1  -53.1
    211.0  12125  -49.8  -55.1
    202.0  12414  -52.3  -58.2
    200.0  12480  -52.9  -58.9
    196.0  12608  -53.9  -60.3
    188.0  12873  -56.0  -63.0
    178.0  13221  -58.7  -66.7
    175.0  13325  -59.6  -67.6
    168.0  13575  -61.9  -69.9
    164.0  13723  -63.2  -71.2
    150.0  14270  -68.1  -76.1
    134.0  14923  -72.6  -80.6
    108.0  16173  -81.3  -89.3
    107.0  16227  -81.7  -89.7
    104.0  16388  -79.7  -87.7
    101.0  16553  -77.7  -85.7
    100.0  16610  -77.9  -85.9
     96.0  16842  -78.4  -86.4
     94.0  16962  -78.7  -86.7
     91.0  17146  -79.1  -87.1
     86.0  17467  -79.8  -87.8
     84.3  17581  -80.1  -88.1
     84.0  17602  -79.8  -87.8
     83.0  17671  -78.8  -86.8
     82.0  17741  -77.7  -85.7
     80.0  17885  -75.6  -83.6
     79.0  17958  -74.5  -82.5
     77.0  18106  -72.3  -80.3
     74.9  18267  -69.9  -77.9
     70.0  18670  -69.5  -77.5
     67.0  18933  -67.4  -76.1
     65.7  19051  -66.5  -75.5
     61.0  19498  -67.3  -77.1
     59.8  19618  -67.5  -77.5
     59.7  19628  -67.5  -94.5
     58.0  19801  -67.8  -94.8
     51.0  20571  -69.3  -96.3
     50.0  20690  -69.5  -96.5
     49.5  20750  -69.5  -96.5
     46.0  21194  -67.1  -94.8
     42.0  21746  -64.2  -92.8
     40.1  22026  -62.7  -91.7
     38.0  22358  -62.7  -91.7
     36.0  22691  -62.7  -91.7
     35.4  22794  -62.7  -91.7`;

function val(x, k) {
  const v = x[k];
  return (v === undefined || v === null || Number.isNaN(v)) ? MODEL.feature_medians[k] : v;
}

function predict(x) {
  const f = MODEL.features;
  if (MODEL.kind === "logistic") {
    let z = MODEL.intercept;
    for (let i = 0; i < f.length; i++) z += MODEL.coef[i] * ((val(x, f[i]) - MODEL.mean[i]) / MODEL.scale[i]);
    return 1 / (1 + Math.exp(-z));
  }
  let raw = MODEL.init;
  for (const t of MODEL.trees) {
    let n = 0;
    while (t.l[n] !== -1) n = (val(x, f[t.f[n]]) <= t.t[n]) ? t.l[n] : t.r[n];
    raw += MODEL.learning_rate * t.v[n];
  }
  return 1 / (1 + Math.exp(-raw));
}

function explain(x) {
  const base = predict(x);
  const out = [];
  for (const k of MODEL.features) {
    const probe = Object.assign({}, x);
    probe[k] = MODEL.feature_medians[k];
    out.push({ feature: k, delta: base - predict(probe), value: val(x, k), median: MODEL.feature_medians[k] });
  }
  return out.sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
}

function parseSounding(text) {
  const levels = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line || /^[A-Za-z#]/.test(line) || /^-+$/.test(line)) continue;
    const parts = line.split(/[\s,]+/).filter(Boolean).map(Number);
    if (parts.length < 4 || parts.some(Number.isNaN)) continue;
    const [p, z, t, td, rh] = parts;
    if (!(p > 0) || !(p <= 1100)) continue;
    levels.push({ p, z, t, td, rh: parts.length >= 5 ? rh : null });
  }
  return levels;
}

function setGauge(p) {
  const pct = Math.max(0, Math.min(1, p)) * 100;
  document.getElementById("prob").textContent = pct.toFixed(1) + "%";
  document.getElementById("gauge-fill").style.width = pct + "%";
  const thr = MODEL.threshold * 100;
  document.getElementById("gauge-thr").style.left = thr + "%";
  const lab = document.getElementById("prob-label");
  const ratio = p / Math.max(MODEL.metrics.base_rate, 1e-6);
  lab.textContent = p >= MODEL.threshold
    ? "above the alert threshold - roughly " + ratio.toFixed(1) + "x the base rate"
    : "below the alert threshold - roughly " + ratio.toFixed(1) + "x the base rate";
}

function renderDrivers(x) {
  const el = document.getElementById("drivers");
  const ex = explain(x).slice(0, 7);
  const max = Math.max(...ex.map(d => Math.abs(d.delta)), 0.01);
  el.innerHTML = ex.map(d => {
    const pct = (d.delta * 100);
    const w = Math.abs(d.delta) / max * 100;
    const dir = pct >= 0 ? "up" : "down";
    return `<div class="driver">
      <div class="dname">${NICE[d.feature] || d.feature}
        <span class="dval">${fmt(d.value)}${UNITS[d.feature] || ""} vs typical ${fmt(d.median)}</span></div>
      <div class="dbar"><div class="dfill ${dir}" style="width:${w}%"></div></div>
      <div class="dpct">${pct >= 0 ? "+" : ""}${pct.toFixed(1)} pts</div>
    </div>`;
  }).join("");
}

function fmt(v) {
  if (v === null || v === undefined || Number.isNaN(v)) return "--";
  const a = Math.abs(v);
  return a >= 100 ? v.toFixed(0) : a >= 10 ? v.toFixed(1) : v.toFixed(2);
}

function update() {
  const p = predict(STATE);
  setGauge(p);
  renderDrivers(STATE);
}

function buildManual() {
  const box = document.getElementById("manual-fields");
  box.innerHTML = MANUAL.map(k => `
    <label class="field">
      <span>${NICE[k] || k}${UNITS[k] ? " (" + UNITS[k] + ")" : ""}</span>
      <input type="number" step="any" data-feature="${k}" value="${fmt(MODEL.feature_medians[k])}">
    </label>`).join("");
  box.querySelectorAll("input").forEach(inp => {
    inp.addEventListener("input", () => {
      const k = inp.dataset.feature;
      const v = parseFloat(inp.value);
      STATE[k] = Number.isNaN(v) ? MODEL.feature_medians[k] : v;
      update();
    });
  });
}

function applyIndices(idx) {
  STATE = Object.assign({}, MODEL.feature_medians, {});
  for (const k of MODEL.features) if (idx[k] !== undefined && idx[k] !== null && !Number.isNaN(idx[k])) STATE[k] = idx[k];
  const month = new Date().getMonth() + 1;
  STATE.month_sin = Math.sin(2 * Math.PI * month / 12);
  STATE.month_cos = Math.cos(2 * Math.PI * month / 12);
  buildManual();
  document.querySelectorAll("#manual-fields input").forEach(inp => {
    const k = inp.dataset.feature;
    inp.value = fmt(STATE[k]);
  });
  update();
}

function renderMetrics() {
  const m = MODEL.metrics;
  const rows = [
    ["Held-out period", m.n + " soundings, " + m.positives + " extreme-rain events"],
    ["Base rate", (m.base_rate * 100).toFixed(2) + "% - the score a coin-flip with the right odds would get"],
    ["ROC AUC", m.roc_auc == null ? "n/a" : m.roc_auc.toFixed(3) + (m.roc_auc_ci95 ? " (95% CI " + m.roc_auc_ci95[0].toFixed(2) + "-" + m.roc_auc_ci95[1].toFixed(2) + ")" : "")],
    ["Average precision", m.average_precision == null ? "n/a" : m.average_precision.toFixed(3)],
    ["Brier score", m.brier.toFixed(4) + " (lower is better)"],
    ["At the " + (m.threshold * 100).toFixed(0) + "% alert threshold", "precision " + (m.precision * 100).toFixed(0) + "%, recall " + (m.recall * 100).toFixed(0) + "%, F1 " + m.f1.toFixed(2)],
    ["Confusion matrix", m.confusion.tp + " hits, " + m.confusion.fp + " false alarms, " + m.confusion.fn + " misses, " + m.confusion.tn + " correct negatives"]
  ];
  document.getElementById("metrics").innerHTML = rows.map(r => `<div class="mrow"><div class="mk">${r[0]}</div><div class="mv">${r[1]}</div></div>`).join("");

  const imp = (MODEL.importance || []).slice(0, 10);
  const mx = Math.max(...imp.map(i => i.value), 1e-9);
  document.getElementById("importance").innerHTML =
    "<h3>What the model leans on</h3>" + imp.map(i =>
      `<div class="driver"><div class="dname">${i.label}</div>
       <div class="dbar"><div class="dfill up" style="width:${i.value / mx * 100}%"></div></div></div>`).join("");

  document.getElementById("meaning").innerHTML = `
    <p><strong>It is a probability of a rainfall event, not a forecast of a cloudburst.</strong>
    The target is an extreme-rain event for this location: 20 mm or more in any six hours within the
    24 hours after the sounding. That is roughly the top 2% of soundings and about 80 mm/day if
    sustained. It is <em>not</em> the India Meteorological Department definition of a cloudburst
    (100 mm in one hour), which this rainfall dataset cannot resolve.</p>
    <p>It is a single point in space and time. One sounding describes one column of air at one
    moment; storms that miss the column but flood the city will score low, and humid unstable
    columns that never produce rain will score high.</p>
    <p>It was trained on ${MODEL.train_range || "2016-2026"} and knows nothing about conditions
    outside that range, about climate change since then, or about anything the soundings do not
    measure, such as sea-breeze convergence, orography or nearby systems.</p>
    <p>Do not use it for warnings, evacuation or any decision where being wrong costs someone
    something. It is a research demonstration.</p>`;
}

function renderFigures() {
  const kind = MODEL.kind === "gbdt" ? "gbdt" : "logistic";
  const base = "figs/";
  document.getElementById("fig-roc").src = base + "roc_" + kind + ".png";
  document.getElementById("fig-pr").src = base + "pr_" + kind + ".png";
  document.getElementById("fig-cal").src = base + "cal_" + kind + ".png";
}

async function boot() {
  MODEL = await (await fetch("model.json")).json();
  STATE = Object.assign({}, MODEL.feature_medians);
  buildManual();
  renderMetrics();
  renderFigures();
  document.getElementById("repo-link").href = MODEL.repo_url || "#";
  setGauge(0);
  document.getElementById("prob").textContent = "--";
  document.getElementById("prob-label").textContent = "load a sounding to get a number";

  document.querySelectorAll(".tab").forEach(t => t.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(x => x.classList.remove("active"));
    t.classList.add("active");
    document.getElementById("pane-paste").classList.toggle("hidden", t.dataset.tab !== "paste");
    document.getElementById("pane-manual").classList.toggle("hidden", t.dataset.tab !== "manual");
  }));

  document.getElementById("btn-example").addEventListener("click", () => {
    document.getElementById("sounding").value = EXAMPLE.trim();
    document.getElementById("btn-parse").click();
  });

  document.getElementById("btn-parse").addEventListener("click", () => {
    const msg = document.getElementById("parse-msg");
    const levels = parseSounding(document.getElementById("sounding").value);
    if (levels.length < 5) { msg.textContent = "Could not read enough levels - need at least 5 lines of pressure, height, temperature, dewpoint."; return; }
    const idx = indices(levels);
    if (!idx) { msg.textContent = "That profile is missing surface temperature or dewpoint, so CAPE cannot be computed."; return; }
    applyIndices(idx);
    msg.textContent = "Read " + levels.length + " levels. Surface " + fmt(idx.p_sfc) + " hPa, " + fmt(idx.t_sfc) + "\u00b0C, dewpoint " + fmt(idx.td_sfc) + "\u00b0C. CAPE " + fmt(idx.cape_sb) + " J/kg, lifted index " + fmt(idx.lifted_index) + " K.";
  });

  document.getElementById("btn-reset-median").addEventListener("click", () => {
    STATE = Object.assign({}, MODEL.feature_medians);
    buildManual();
    update();
  });
}

boot();
