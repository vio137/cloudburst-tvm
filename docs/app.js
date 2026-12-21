/* Extreme-rain predictor.
 *
 * Three ways in:
 *   1. a date in the record  - the model's answer for a launch we have, next to what happened
 *   2. a future date         - a profile built from the Open-Meteo forecast, labelled as such
 *   3. a pasted sounding     - any profile, scored directly
 *
 * Everything runs in the page. The only network call is the forecast lookup in mode 2.
 */
let MODEL = null, RECORD = null, STATE = null, MODE = "record";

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
  cape_sb: " J/kg", cin_sb: " J/kg", cape_ml: " J/kg", cape_mu: " J/kg", cin_mu: " J/kg",
  lifted_index: " K", k_index: " K", total_totals: " K", sweat: "", showalter: " K",
  precipitable_water: " mm", lapse_850_500: " K/km", lapse_700_500: " K/km",
  lapse_sfc_700: " K/km", shear_0_6km: " m/s", shear_0_3km: " m/s", freezing_level: " m",
  t500: " C", t850: " C", td850: " C", t700: " C", dd_700: " K", dd_850: " K",
  rh_sfc: "%", mixr_sfc: " g/kg", wind850: " m/s", wind500: " m/s",
  dir850: " deg", dir500: " deg", month_sin: "", month_cos: "", is_00z: ""
};
const MANUAL = ["cape_sb", "cin_sb", "cape_mu", "lifted_index", "k_index", "total_totals",
  "precipitable_water", "lapse_700_500", "shear_0_6km", "td850", "t500", "freezing_level", "dd_700"];

const EXAMPLE = ``;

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
    const [p, z, t, td] = parts;
    if (!(p > 0) || !(p <= 1100)) continue;
    levels.push({ p, z, t, td, rh: parts.length >= 5 ? parts[4] : null });
  }
  return levels;
}

function fmt(v) {
  if (v === null || v === undefined || Number.isNaN(v)) return "--";
  const a = Math.abs(v);
  return a >= 100 ? v.toFixed(0) : a >= 10 ? v.toFixed(1) : v.toFixed(2);
}

function setGauge(p, caption) {
  const pct = Math.max(0, Math.min(1, p)) * 100;
  document.getElementById("prob").textContent = pct.toFixed(1) + "%";
  document.getElementById("gauge-fill").style.width = pct + "%";
  document.getElementById("gauge-thr").style.left = (MODEL.threshold * 100) + "%";
  document.getElementById("prob-label").textContent = caption;
}

function renderDrivers(x) {
  const el = document.getElementById("drivers");
  const ex = explain(x).slice(0, 7);
  const max = Math.max(...ex.map(d => Math.abs(d.delta)), 0.01);
  el.innerHTML = ex.map(d => {
    const pct = d.delta * 100, w = Math.abs(d.delta) / max * 100;
    return `<div class="driver">
      <div class="dname">${NICE[d.feature] || d.feature}
        <span class="dval">${fmt(d.value)}${UNITS[d.feature] || ""} vs typical ${fmt(d.median)}</span></div>
      <div class="dbar"><div class="dfill ${pct >= 0 ? "up" : "down"}" style="width:${w}%"></div></div>
      <div class="dpct">${pct >= 0 ? "+" : ""}${pct.toFixed(1)} pts</div>
    </div>`;
  }).join("");
}

function vectorToObject(vec) {
  const o = {};
  RECORD.features.forEach((f, i) => { o[f] = vec[i]; });
  return o;
}

/* ---------- mode 1: a date in the record ---------- */
function findRecord(dateStr, hour) {
  const want = dateStr + "T" + String(hour).padStart(2, "0") + ":00Z";
  let exact = RECORD.rows.find(r => r.t === want);
  if (exact) return { row: exact, exact: true };
  const day = RECORD.rows.filter(r => r.t.slice(0, 10) === dateStr);
  if (day.length) {
    day.sort((a, b) => Math.abs(parseInt(a.t.slice(11, 13)) - hour) - Math.abs(parseInt(b.t.slice(11, 13)) - hour));
    return { row: day[0], exact: false };
  }
  return { row: null, exact: false };
}

function runRecord() {
  const date = document.getElementById("rec-date").value;
  const hour = parseInt(document.getElementById("rec-hour").value, 10);
  const out = document.getElementById("rec-out");
  if (!date) { out.innerHTML = ""; return; }
  const hit = findRecord(date, hour);
  if (!hit.row) {
    const near = RECORD.rows.map(r => r.t.slice(0, 10)).filter((v, i, a) => a.indexOf(v) === i);
    const before = near.filter(d => d < date).slice(-1)[0];
    const after = near.find(d => d > date);
    out.innerHTML = `<p class="msg warn">No sounding in the record on ${date}. The nearest dates with one are
      ${before ? `<button class="link" data-date="${before}">${before}</button>` : ""}
      ${after ? ` and <button class="link" data-date="${after}">${after}</button>` : ""}.</p>`;
    out.querySelectorAll("[data-date]").forEach(b => b.addEventListener("click", () => {
      document.getElementById("rec-date").value = b.dataset.date;
      runRecord();
    }));
    return;
  }
  const x = vectorToObject(hit.row.f);
  const p = predict(x);
  STATE = x;
  const crossed = hit.row.y === 1;
  setGauge(p, `${hit.exact ? "" : "nearest launch " + hit.row.t.slice(0, 16).replace("T", " ") + "Z; "}` +
    (p >= MODEL.threshold ? "above" : "below") + ` the alert threshold, and the rain ${crossed ? "did" : "did not"} cross it`);
  renderDrivers(x);
  out.innerHTML = `<div class="verdict ${crossed ? "yes" : "no"}">
      <strong>What actually happened:</strong> ${crossed ? "yes" : "no"} - the largest 6-hour total in the
      24 hours after this launch was <strong>${hit.row.r} mm</strong>, against a threshold of 20 mm.
      ${crossed && p < MODEL.threshold ? " The model missed this one." : ""}
      ${!crossed && p >= MODEL.threshold ? " This was a false alarm." : ""}
    </div>`;
}

/* ---------- mode 2: a future date ---------- */
const PLEVELS = [1000, 925, 850, 700, 600, 500, 400, 300, 250, 200, 150, 100];

async function forecastProfile(date, hour) {
  const vars = ["surface_pressure", "temperature_2m", "relative_humidity_2m"];
  for (const p of PLEVELS) {
    vars.push(`temperature_${p}hPa`, `relative_humidity_${p}hPa`,
              `geopotential_height_${p}hPa`, `wind_speed_${p}hPa`, `wind_direction_${p}hPa`);
  }
  const url = "https://api.open-meteo.com/v1/forecast?latitude=8.4833&longitude=76.95" +
    "&hourly=" + vars.join(",") + "&start_date=" + date + "&end_date=" + date + "&timezone=UTC";
  const r = await fetch(url);
  if (!r.ok) throw new Error("forecast request failed: " + r.status);
  const d = await r.json();
  const h = d.hourly;
  let idx = h.time.findIndex(t => t.slice(11, 13) === String(hour).padStart(2, "0"));
  if (idx < 0) throw new Error("no forecast hour returned");
  const num = v => (v === null || v === undefined || Number.isNaN(v)) ? null : v;
  const levels = [];
  const sp = num(h.surface_pressure[idx]);
  if (sp) levels.push({ p: sp, z: 60, t: num(h.temperature_2m[idx]), td: null,
                        rh: num(h.relative_humidity_2m[idx]), wdir: null, wspd: null });
  for (const p of PLEVELS) {
    const t = num(h[`temperature_${p}hPa`][idx]);
    const rh = num(h[`relative_humidity_${p}hPa`][idx]);
    if (t === null || rh === null) continue;
    const ws = num(h[`wind_speed_${p}hPa`][idx]);
    levels.push({ p, z: num(h[`geopotential_height_${p}hPa`][idx]), t, td: null, rh,
                  wdir: num(h[`wind_direction_${p}hPa`][idx]),
                  wspd: ws === null ? null : ws / 3.6 });
  }
  levels.sort((a, b) => b.p - a.p);
  return levels;
}

async function runForecast() {
  const date = document.getElementById("fc-date").value;
  const hour = parseInt(document.getElementById("fc-hour").value, 10);
  const out = document.getElementById("fc-out");
  if (!date) { out.innerHTML = ""; return; }
  const when = new Date(date + "T" + String(hour).padStart(2, "0") + ":00Z");
  const days = (when - new Date()) / 86400000;
  if (days > 16) {
    out.innerHTML = `<p class="msg warn">That date is ${Math.round(days)} days away. The forecast this page
      reads only reaches about 16 days ahead, so there is no profile to score. Pick a nearer date, or paste a
      sounding if you have one.</p>`;
    setGauge(0, "no forecast available for that date");
    document.getElementById("prob").textContent = "--";
    return;
  }
  out.innerHTML = `<p class="msg">Fetching the forecast profile…</p>`;
  try {
    const levels = await forecastProfile(date, hour);
    if (levels.length < 5) throw new Error("too few levels in the forecast profile");
    const idx = indices(levels);
    if (!idx) throw new Error("the forecast profile has no surface humidity");
    STATE = Object.assign({}, MODEL.feature_medians);
    for (const k of MODEL.features) if (idx[k] !== undefined && idx[k] !== null) STATE[k] = idx[k];
    const m = when.getUTCMonth() + 1;
    STATE.month_sin = Math.sin(2 * Math.PI * m / 12);
    STATE.month_cos = Math.cos(2 * Math.PI * m / 12);
    STATE.is_00z = hour === 0 ? 1 : 0;
    const p = predict(STATE);
    setGauge(p, "FORECAST-BASED - from a predicted profile, not a measured one");
    renderDrivers(STATE);
    out.innerHTML = `<div class="verdict forecast">
      <strong>Forecast-based.</strong> This number comes from Open-Meteo's predicted profile for
      ${date} ${String(hour).padStart(2, "0")}:00Z - ${levels.length} levels - not from a radiosonde.
      The model was trained only on measured launches, so treat this as an indication, not a measurement.
      Indices derived from the forecast: CAPE, CIN, lifted index, K index, total totals, SWEAT,
      Showalter, precipitable water, lapse rates, shear and freezing level, all computed from those
      ${levels.length} levels rather than the ~90 a real sounding carries. Nothing is zero-filled;
      any level the forecast did not return was left out.
    </div>`;
  } catch (e) {
    out.innerHTML = `<p class="msg warn">Could not build a forecast profile: ${e.message}.</p>`;
  }
}

/* ---------- mode 3: a pasted sounding ---------- */
function buildManual() {
  const box = document.getElementById("manual-fields");
  box.innerHTML = MANUAL.map(k => `
    <label class="field"><span>${NICE[k] || k}${UNITS[k] ? " (" + UNITS[k].trim() + ")" : ""}</span>
      <input type="number" step="any" data-feature="${k}" value="${fmt(MODEL.feature_medians[k])}"></label>`).join("");
  box.querySelectorAll("input").forEach(inp => inp.addEventListener("input", () => {
    const k = inp.dataset.feature, v = parseFloat(inp.value);
    STATE[k] = Number.isNaN(v) ? MODEL.feature_medians[k] : v;
    setGauge(predict(STATE), "edited by hand");
    renderDrivers(STATE);
  }));
}

function applyIndices(idx) {
  STATE = Object.assign({}, MODEL.feature_medians);
  for (const k of MODEL.features) if (idx[k] !== undefined && idx[k] !== null) STATE[k] = idx[k];
  const m = new Date().getUTCMonth() + 1;
  STATE.month_sin = Math.sin(2 * Math.PI * m / 12);
  STATE.month_cos = Math.cos(2 * Math.PI * m / 12);
  buildManual();
  document.querySelectorAll("#manual-fields input").forEach(inp => {
    inp.value = fmt(STATE[inp.dataset.feature]);
  });
  const p = predict(STATE);
  setGauge(p, (p >= MODEL.threshold ? "above" : "below") + " the alert threshold");
  renderDrivers(STATE);
}

function renderMetrics() {
  const m = MODEL.metrics;
  const rows = [
    ["Held-out period", m.n + " soundings, " + m.positives + " extreme-rain events"],
    ["Base rate", (m.base_rate * 100).toFixed(2) + "%"],
    ["ROC AUC", m.roc_auc == null ? "n/a" : m.roc_auc.toFixed(3) + (m.roc_auc_ci95 ? " (95% CI " + m.roc_auc_ci95[0].toFixed(2) + "-" + m.roc_auc_ci95[1].toFixed(2) + ")" : "")],
    ["Average precision", m.average_precision == null ? "n/a" : m.average_precision.toFixed(3)],
    ["Brier score", m.brier.toFixed(4) + " (lower is better)"],
    ["At the " + (m.threshold * 100).toFixed(1) + "% alert threshold", "precision " + (m.precision * 100).toFixed(0) + "%, recall " + (m.recall * 100).toFixed(0) + "%"],
    ["Confusion matrix", m.confusion.tp + " hits, " + m.confusion.fp + " false alarms, " + m.confusion.fn + " misses, " + m.confusion.tn + " correct negatives"]
  ];
  document.getElementById("metrics").innerHTML = rows.map(r => `<div class="mrow"><div class="mk">${r[0]}</div><div class="mv">${r[1]}</div></div>`).join("");
  const imp = (MODEL.importance || []).slice(0, 10);
  const mx = Math.max(...imp.map(i => i.value), 1e-9);
  document.getElementById("importance").innerHTML = "<h3>What the model leans on</h3>" + imp.map(i =>
    `<div class="driver"><div class="dname">${i.label}</div>
     <div class="dbar"><div class="dfill up" style="width:${i.value / mx * 100}%"></div></div></div>`).join("");
  const kind = MODEL.kind === "gbdt" ? "gbdt" : "logistic";
  document.getElementById("fig-roc").src = "figs/roc_" + kind + ".png";
  document.getElementById("fig-pr").src = "figs/pr_" + kind + ".png";
  document.getElementById("fig-cal").src = "figs/cal_" + kind + ".png";
  document.getElementById("meaning").innerHTML = `
    <p><strong>It is a probability of a rainfall event, not a forecast of a cloudburst.</strong>
    The target is an extreme-rain event for this location: 20 mm or more in any six hours within the
    24 hours after the sounding. That is roughly the top 2% of soundings. It is <em>not</em> the India
    Meteorological Department definition of a cloudburst (100 mm in one hour), which this rainfall
    dataset cannot resolve - its largest hourly total in eleven years is 27.8 mm.</p>
    <p>One sounding describes one column of air at one moment. Storms that miss the column but flood
    the city score low; humid unstable columns that never rain score high.</p>
    <p>Trained on ${MODEL.train_range}, ${MODEL.n_train_rows} soundings. It knows nothing outside that
    range and nothing the soundings do not measure.</p>
    <p>Not for warnings, evacuation, or any decision where being wrong costs someone something.</p>`;
}

async function boot() {
  MODEL = await (await fetch("model.json")).json();
  RECORD = await (await fetch("record.json")).json();
  STATE = Object.assign({}, MODEL.feature_medians);
  buildManual();
  renderMetrics();
  document.getElementById("repo-link").href = MODEL.repo_url || "#";
  document.getElementById("prob").textContent = "--";
  document.getElementById("prob-label").textContent = "pick a date, or paste a sounding";

  const dates = RECORD.rows.map(r => r.t.slice(0, 10));
  const uniq = dates.filter((v, i, a) => a.indexOf(v) === i);
  document.getElementById("rec-date").value = uniq[uniq.length - 1];
  document.getElementById("rec-date").max = uniq[uniq.length - 1];
  const today = new Date().toISOString().slice(0, 10);
  document.getElementById("fc-date").value = today;
  document.getElementById("record-count").textContent =
    RECORD.rows.length + " launches, " + uniq[0] + " to " + uniq[uniq.length - 1];

  document.querySelectorAll(".tab").forEach(t => t.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(x => x.classList.remove("active"));
    t.classList.add("active");
    MODE = t.dataset.tab;
    for (const m of ["record", "forecast", "paste"]) {
      document.getElementById("pane-" + m).classList.toggle("hidden", m !== MODE);
    }
    if (MODE === "record") runRecord();
  }));

  document.getElementById("rec-date").addEventListener("change", runRecord);
  document.getElementById("rec-hour").addEventListener("change", runRecord);
  document.getElementById("fc-go").addEventListener("click", runForecast);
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
    msg.textContent = "Read " + levels.length + " levels. Surface " + fmt(idx.p_sfc) + " hPa, " + fmt(idx.t_sfc) + " C, dewpoint " + fmt(idx.td_sfc) + " C. CAPE " + fmt(idx.cape_sb) + " J/kg, lifted index " + fmt(idx.lifted_index) + " K.";
  });
  document.getElementById("btn-reset-median").addEventListener("click", () => {
    STATE = Object.assign({}, MODEL.feature_medians);
    buildManual();
    setGauge(predict(STATE), "typical sounding");
    renderDrivers(STATE);
  });

  runRecord();
}

boot();
