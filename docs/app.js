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

const EXAMPLE = `# 2022-08-04 23Z launch, Thiruvananthapuram (43371)
# pressure(hPa) height(m) temp(C) dewpoint(C)
   1001.0     66   24.2   23.9
    964.5    390   22.3   21.7
    926.2    744   20.7   20.0
    887.0   1118   21.2  -37.3
    851.6   1474   27.4   27.4
    818.0   1831   23.4   22.0
    785.1   2184   21.1   20.0
    751.2   2564   16.4   16.3
    721.8   2900    9.3    9.3
    697.6   3186   11.6   11.6
    674.4   3470   11.9   11.7
    644.1   3854    9.6    9.6
    616.4   4220    8.9    8.1
    588.3   4605    6.0    5.9
    562.7   4969    3.8    3.8
    538.1   5330    1.5    1.5
    514.8   5687   -0.7   -0.7
    494.4   6008   -2.9   -2.9
    473.8   6346   -4.7   -4.7
    454.0   6682   -6.6   -6.6
    435.8   6999   -8.9   -8.9
    418.9   7304  -11.2  -11.2
    403.5   7591  -13.0  -13.0
    387.2   7904  -15.2  -15.4
    371.9   8208  -17.5  -17.8
    358.1   8492  -19.7  -20.1
    345.3   8760  -21.6  -22.1
    333.5   9015  -23.6  -24.4
    321.8   9276  -25.6  -26.7
    310.3   9539  -27.8  -29.0
    297.1   9848  -30.5  -31.6
    282.2  10211  -33.6  -34.4
    265.1  10645  -37.5  -38.0
    248.3  11093  -41.6  -42.1
    230.2  11600  -46.3  -46.4
    219.0  11932  -48.7  -48.7
    208.5  12253  -51.5  -84.2
    199.8  12526  -54.2  -54.5
    193.2  12742  -56.3  -57.0
    186.4  12969  -58.3  -59.4
    179.6  13199  -60.6  -62.0
    172.7  13444  -62.6  -64.3
    165.3  13713  -64.9  -66.8
    158.3  13974  -66.9  -68.9
    151.0  14257  -69.4  -71.4
    144.6  14514  -70.8  -72.8
    138.5  14768  -73.7  -75.5
    132.6  15022  -75.5  -77.3
    126.9  15275  -77.8  -79.3
    121.0  15545  -80.2  -81.3
    115.2  15823  -82.7  -83.4
    110.0  16079  -84.8  -85.1
    105.3  16321  -84.4  -84.8
    100.3  16602  -73.8  -75.6
     95.8  16876  -70.9  -72.9
     91.9  17122  -68.5  -70.6
     87.3  17426  -69.8  -71.8
     82.9  17735  -71.5  -73.5
     78.5  18062  -70.2  -72.2
     74.0  18413  -71.3  -73.3
     70.1  18730  -71.7  -73.6
     66.8  19018  -71.0  -73.1
     63.5  19318  -72.2  -74.2
     60.3  19618  -72.1  -74.1
     57.7  19882  -69.6  -71.7
     55.3  20142  -67.5  -69.6
     52.7  20428  -67.4  -69.5
     50.4  20702  -67.0  -69.2
     48.1  20986  -63.9  -66.3
     45.7  21303  -59.4  -62.0
     43.2  21654  -57.2  -59.9
     41.3  21952  -56.8  -59.9
     39.3  22265  -55.9  -59.5
     37.3  22586  -57.0  -60.9
     35.5  22910  -57.8  -62.1
     33.7  23238  -55.6  -60.6
     32.0  23562  -56.1  -61.3
     30.4  23893  -54.4  -60.4
     29.0  24212  -55.0  -61.3
     27.5  24535  -55.4  -61.9
     26.2  24849  -55.2  -62.0
     24.9  25169  -54.3  -61.6
     23.7  25491  -53.8  -61.6
     22.5  25831  -52.6  -61.0
     21.3  26174  -52.1  -61.0
     20.3  26508  -53.9  -62.8
     19.3  26843  -53.0  -62.6
     18.3  27191  -50.3  -60.8
     17.4  27513  -52.2  -62.2
     15.7  28166  -50.0  -61.9`;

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
