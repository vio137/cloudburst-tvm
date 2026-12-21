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

function calibratedThreshold(m) {
  // The line drawn on the gauge, the caption and the verdict must all come from one number, and
  // that number is the calibrated threshold: the raw profile threshold means something different
  // once the Platt scale is applied. Missing means the page says so, rather than quietly keeping
  // the raw value and labelling a number against a line it did not use.
  const c = m && m.calibration;
  const t = c && c.after ? c.after.threshold : undefined;
  return (typeof t === "number" && t > 0 && t < 1) ? t : null;
}

function aboveBelow(p) {
  return MODEL.threshold == null ? "" : (p >= MODEL.threshold ? "Above" : "Below");
}

function thresholdNote(p) {
  return MODEL.threshold == null
    ? "No calibrated evaluation threshold in this model build, so this number has no line to sit against. "
    : aboveBelow(p) + " the evaluation threshold. ";
}

function calibrated(p0) {
  const c = MODEL.calibration;
  if (!c || c.platt_a === undefined) return p0;
  const z = Math.log(Math.max(p0, 1e-6) / Math.max(1 - p0, 1e-6));
  return 1 / (1 + Math.exp(-(c.platt_a * z + c.platt_b)));
}

function predict(x) {
  const f = MODEL.features;
  if (MODEL.kind === "logistic") {
    let z = MODEL.intercept;
    for (let i = 0; i < f.length; i++) z += MODEL.coef[i] * ((val(x, f[i]) - MODEL.mean[i]) / MODEL.scale[i]);
    return calibrated(1 / (1 + Math.exp(-z)));
  }
  let raw = MODEL.init;
  for (const t of MODEL.trees) {
    let n = 0;
    while (t.l[n] !== -1) n = (val(x, f[t.f[n]]) <= t.t[n]) ? t.l[n] : t.r[n];
    raw += MODEL.learning_rate * t.v[n];
  }
  return calibrated(1 / (1 + Math.exp(-raw)));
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
  const marker = document.getElementById("gauge-thr");
  if (MODEL.threshold == null) {
    marker.style.display = "none";
  } else {
    marker.style.display = "";
    marker.style.left = (MODEL.threshold * 100) + "%";
  }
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
  const stamp = hit.row.t.slice(0, 16).replace("T", " ") + "Z";
  setGauge(p, thresholdNote(p) + `The rain ${crossed ? "did" : "did not"} cross it.`);
  document.getElementById("scored").textContent =
    "Scored: " + stamp + (hit.exact ? " (reanalysis profile)" : " (nearest reanalysis profile to that date)");
  renderDrivers(x);
  const card = document.querySelector(".result-card");
  if (card && window.innerWidth < 900) card.scrollIntoView({ behavior: "smooth", block: "start" });
  out.innerHTML = `<div class="verdict ${crossed ? "yes" : "no"}">
      <strong>What actually happened:</strong> ${crossed ? "yes" : "no"} - the largest 6-hour total in the
      24 hours after this launch was <strong>${hit.row.r} mm</strong>, against a threshold of 20 mm.
      ${crossed && MODEL.threshold != null && p < MODEL.threshold ? " The model missed this one." : ""}
      ${!crossed && MODEL.threshold != null && p >= MODEL.threshold ? " This was a false alarm." : ""}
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
    document.getElementById("scored").textContent = "";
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
    setGauge(p, "FORECAST-BASED - from a forecast profile, not the reanalysis grid");
    document.getElementById("scored").textContent =
      "Scored: " + date + " " + String(hour).padStart(2, "0") + ":00Z (forecast profile, " +
      levels.length + " levels)";
    renderDrivers(STATE);
    out.innerHTML = `<div class="verdict forecast">
      <strong>Forecast-based.</strong> This number comes from Open-Meteo's predicted profile for
      ${date} ${String(hour).padStart(2, "0")}:00Z - ${levels.length} levels - not from a radiosonde.
      The model was trained on reanalysis profiles, so treat this as an indication.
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
  setGauge(p, MODEL.threshold == null
    ? "no calibrated evaluation threshold in this model build"
    : (p >= MODEL.threshold ? "above" : "below") + " the evaluation threshold");
  renderDrivers(STATE);
}

function renderMetrics() {
  const m = MODEL.metrics;
  const c = MODEL.calibration;
  // Order matters: the gauge line first, then the balloon evidence behind it, then the model's own
  // hold-out on reanalysis profiles as supporting context. Leading with the profile block invites a
  // reader to take its raw threshold for the line drawn on the gauge.
  const rows = [];
  if (c && c.after && MODEL.threshold == null) {
    rows.push(["The line on the gauge", "not available - this model build carries no calibrated " +
      "threshold, so no line is drawn and no number is called above or below one"]);
  }
  if (c && c.after) {
    rows.push(
      ["The line on the gauge", (c.after.threshold * 100).toFixed(1) +
        "% - the calibrated evaluation threshold, chosen on real balloons (see below), not on the profiles"],
      ["Calibration", "Platt scaling on the model logit, fitted on the " + c.fit_on.n +
        " real balloons up to 2021 (" + c.fit_on.positives + " events)"],
      ["Checked on real balloons", c.evaluated_on.n + " launches from 2022 onward, " +
        c.evaluated_on.positives + " events (base rate " + (c.evaluated_on.base_rate * 100).toFixed(2) + "%)"],
      ["Mean probability there", "was " + (c.before.mean_predicted * 100).toFixed(2) +
        "% before calibration, " + (c.after.mean_predicted * 100).toFixed(2) +
        "% after, against a true " + (c.evaluated_on.base_rate * 100).toFixed(2) + "%"],
      ["Brier on real balloons", c.after.brier.toFixed(4) + " (was " + c.before.brier.toFixed(4) +
        "; the base-rate Brier is " + (c.evaluated_on.base_rate * (1 - c.evaluated_on.base_rate)).toFixed(4) + ")"],
      ["At that line, on those balloons",
        "precision " + (c.after.precision * 100).toFixed(0) + "%, recall " + (c.after.recall * 100).toFixed(0) +
        "% (" + c.after.confusion.tp + " hits, " + c.after.confusion.fp + " false alarms, " +
        c.after.confusion.fn + " misses)"],
      ["Supporting context", "the model's own hold-out on the reanalysis profiles it learned from, below"]
    );
  }
  rows.push(
    ["On profiles: held-out period", m.n + " profiles, " + m.positives + " extreme-rain events"],
    ["On profiles: base rate", (m.base_rate * 100).toFixed(2) + "%"],
    ["On profiles: ROC AUC", m.roc_auc == null ? "n/a" : m.roc_auc.toFixed(3) + (m.roc_auc_ci95 ? " (95% CI " + m.roc_auc_ci95[0].toFixed(2) + "-" + m.roc_auc_ci95[1].toFixed(2) + ")" : "")],
    ["On profiles: average precision", m.average_precision == null ? "n/a" : m.average_precision.toFixed(3)],
    ["On profiles: Brier", m.brier.toFixed(4) + " (lower is better)"],
    ["On profiles: at its own " + (m.threshold * 100).toFixed(1) + "% threshold",
      "precision " + (m.precision * 100).toFixed(0) + "%, recall " + (m.recall * 100).toFixed(0) +
      "% - this is not the line on the gauge"],
    ["On profiles: confusion matrix", m.confusion.tp + " hits, " + m.confusion.fp + " false alarms, " +
      m.confusion.fn + " misses, " + m.confusion.tn + " correct negatives"]
  );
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
    <p>The percentage shown is calibrated against real balloon launches, not just against the
    reanalysis profiles the model learned from. A number of 5% means about five in a hundred such
    soundings were followed by the event - it is a rate, not a forecast of what will happen.</p>
    <p>One sounding describes one column of air at one moment. Storms that miss the column but flood
    the city score low; humid unstable columns that never rain score high.</p>
    <p><strong>The record ends on 17 March 2026.</strong> The NCEP R1 files this model reads stop
    there - the 2026 file has not grown since March - while the rainfall data behind the label runs
    to December 2026. So the nine months after March 2026 are missing from the record, not predicted
    by it, and a date picked after that returns nothing.</p>
    <p>Trained on ${MODEL.train_range}, ${MODEL.n_train_rows} reanalysis profiles. It knows nothing outside that
    range and nothing the soundings do not measure.</p>
    <p>Not for warnings, evacuation, or any decision where being wrong costs someone something.</p>`;
}

async function boot() {
  MODEL = await (await fetch("model.json", { cache: "no-cache" })).json();
  MODEL.threshold = calibratedThreshold(MODEL);
  if (MODEL.threshold == null) {
    console.warn("model.json carries no calibration.after.threshold: the gauge line and the " +
      "above/below verdict are disabled rather than falling back to the raw profile threshold");
  }
  const name = MODEL.kind === "gbdt" ? "gradient-boosted" : "logistic-regression";
  const sub = document.querySelector("header .sub");
  if (sub) sub.textContent = `A ${name} model trained on ten years of reanalysis profiles for ` +
    `station 43371 and reanalysis rainfall. It estimates the chance of an extreme-rain event in ` +
    `the 24 hours after a launch.`;
  RECORD = await (await fetch("record.json", { cache: "no-cache" })).json();
  STATE = Object.assign({}, MODEL.feature_medians);
  buildManual();
  renderMetrics();
  document.getElementById("repo-link").href = MODEL.repo_url || "#";
  document.getElementById("prob").textContent = "--";
  document.getElementById("prob-label").textContent = "pick a date, or paste a sounding";

  const dates = RECORD.rows.map(r => r.t.slice(0, 10));
  const uniq = dates.filter((v, i, a) => a.indexOf(v) === i);
  // open on a launch where the model and the weather agree, so the first view is a real answer
  const withEvent = RECORD.rows.filter(r => r.y === 1);
  const opening = withEvent.length ? withEvent[withEvent.length - 1] : RECORD.rows[RECORD.rows.length - 1];
  document.getElementById("rec-date").value = opening.t.slice(0, 10);
  document.getElementById("rec-hour").value = String(parseInt(opening.t.slice(11, 13), 10));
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
