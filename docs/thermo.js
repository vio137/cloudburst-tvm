/* Convective indices from a sounding, in the browser.
 * Port of scripts/thermo.py; the two are checked against each other on real
 * soundings (see docs/walkthrough-app.md). Formulas are named in the comments
 * and documented in the README.
 */
const RD = 287.04, RV = 461.5, CPD = 1005.7, LV = 2.501e6, G = 9.81, EPS = RD / RV, KAPPA = RD / CPD;

function esat(t) { return 6.112 * Math.exp(17.67 * t / (t + 243.5)); }          // Bolton 1980 eq.10
function mixingRatio(p, td) { const e = esat(td); return 622.0 * e / Math.max(p - e, 1e-6); }
function rhFromTd(t, td) { return 100.0 * esat(td) / esat(t); }
function lclTemp(t, td) {                                                      // Bolton 1980 eq.15
  const tk = t + 273.15, tdk = td + 273.15;
  return 1.0 / (1.0 / (tdk - 56.0) + Math.log(tk / tdk) / 800.0) + 56.0 - 273.15;
}
function lclPressure(t, p, tl) { return p * Math.pow((tl + 273.15) / (t + 273.15), 1.0 / KAPPA); }
function moistLapse(tk, p) {
  const e = esat(tk - 273.15);
  const rs = 622.0 * e / Math.max(p - e, 1e-6) / 1000.0;
  const num = RD * tk + LV * rs;
  const den = p * (CPD + LV * LV * rs * EPS / (RD * tk * tk));
  return num / den;
}

function parcelProfile(pStart, tStart, tdStart, pLevels) {
  const tl = lclTemp(tStart, tdStart);
  let pl = lclPressure(tStart, pStart, tl);
  pl = Math.min(Math.max(pl, Math.min(...pLevels)), pStart);
  const out = {};
  for (const p of pLevels) if (p >= pl) out[p] = (tStart + 273.15) * Math.pow(p / pStart, KAPPA) - 273.15;
  const above = pLevels.filter(p => p < pl);
  if (above.length) {
    const lo = Math.min(...above), hi = pl, steps = 120;
    const dp = (Math.log(hi) - Math.log(lo)) / steps;
    let tk = tl + 273.15, p = hi;
    const cache = {[hi]: tk};
    for (let i = 0; i < steps; i++) {
      const pn = Math.exp(Math.log(p) - dp);
      tk = tk + moistLapse(tk, p) * (pn - p);
      p = pn;
      cache[p] = tk;
    }
    const keys = Object.keys(cache).map(Number).sort((a, b) => a - b);
    for (const pb of above) {
      if (pb >= keys[keys.length - 1]) { out[pb] = cache[keys[keys.length - 1]] - 273.15; continue; }
      if (pb <= keys[0]) { out[pb] = cache[keys[0]] - 273.15; continue; }
      for (let k = 0; k < keys.length - 1; k++) {
        const a = keys[k], b = keys[k + 1];
        if (a <= pb && pb <= b) {
          const w = (Math.log(pb) - Math.log(a)) / (Math.log(b) - Math.log(a));
          out[pb] = (cache[a] * (1 - w) + cache[b] * w) - 273.15;
          break;
        }
      }
    }
  }
  return {prof: out, tlcl: tl, plcl: pl};
}

function parcelAt(prof, p) {
  if (p in prof) return prof[p];
  const keys = Object.keys(prof).map(Number).sort((a, b) => a - b);
  if (p > keys[keys.length - 1] || p < keys[0]) return null;
  for (let i = 0; i < keys.length - 1; i++) {
    const a = keys[i], b = keys[i + 1];
    if (b <= p && p <= a) {
      const w = (Math.log(p) - Math.log(b)) / (Math.log(a) - Math.log(b));
      return prof[b] + w * (prof[a] - prof[b]);
    }
  }
  return null;
}

function capeCin(levels, prof, pStart, pLcl, r0) {
  const pr = levels.filter(l => l.p <= pStart).sort((a, b) => b.p - a.p);
  let cape = 0, cin = 0, seenPos = false;
  const pos = [];
  const parcelR = (p, tk) => {
    if (pLcl != null && p >= pLcl && r0 != null) return r0;
    const e = esat(tk - 273.15);
    return 622.0 * e / Math.max(p - e, 1e-6) / 1000.0;
  };
  for (let i = 0; i < pr.length - 1; i++) {
    const a = pr[i], b = pr[i + 1];
    if (!(a.p in prof) || !(b.p in prof) || a.tv == null || b.tv == null) continue;
    const tpa = prof[a.p] + 273.15, tpb = prof[b.p] + 273.15;
    const tvpa = tpa * (1 + 0.61 * parcelR(a.p, tpa));
    const tvpb = tpb * (1 + 0.61 * parcelR(b.p, tpb));
    const dlnp = Math.log(a.p / b.p);
    const contrib = RD * 0.5 * ((tvpa - a.tv) + (tvpb - b.tv)) * dlnp;
    if (contrib > 0) { seenPos = true; cape += contrib; pos.push([a.p, b.p]); }
    else if (!seenPos) cin += contrib;
  }
  return {cape, cin, lfc: pos.length ? pos[0][0] : null, el: pos.length ? pos[pos.length - 1][1] : null};
}

function heightAtP(levels, pt) {
  const pts = levels.filter(l => l.z != null).sort((a, b) => b.p - a.p);
  if (pts.length < 2) return null;
  if (pt >= pts[0].p) return pts[0].z;
  if (pt <= pts[pts.length - 1].p) return pts[pts.length - 1].z;
  for (let i = 0; i < pts.length - 1; i++) {
    const a = pts[i], b = pts[i + 1];
    if (b.p <= pt && pt <= a.p) {
      const w = (Math.log(pt) - Math.log(b.p)) / (Math.log(a.p) - Math.log(b.p));
      return b.z + w * (a.z - b.z);
    }
  }
  return null;
}

function valueAtP(levels, pt, key) {
  const pts = levels.filter(l => l[key] != null).sort((a, b) => b.p - a.p);
  if (!pts.length) return null;
  if (pt >= pts[0].p) return pts[0][key];
  if (pt <= pts[pts.length - 1].p) return pts[pts.length - 1][key];
  for (let i = 0; i < pts.length - 1; i++) {
    const a = pts[i], b = pts[i + 1];
    if (b.p <= pt && pt <= a.p) {
      const w = (Math.log(pt) - Math.log(b.p)) / (Math.log(a.p) - Math.log(b.p));
      return b[key] + w * (a[key] - b[key]);
    }
  }
  return null;
}

function windAt(levels, pt) {
  const u = valueAtP(levels, pt, 'u'), v = valueAtP(levels, pt, 'v');
  return (u == null || v == null) ? null : [u, v];
}
function shear(levels, pb, pt) {
  const a = windAt(levels, pb), b = windAt(levels, pt);
  if (!a || !b) return null;
  return Math.hypot(b[0] - a[0], b[1] - a[1]);
}
function pAtHeight(levels, zt) {
  const pts = levels.filter(l => l.z != null).sort((a, b) => a.z - b.z);
  if (pts.length < 2 || zt <= pts[0].z) return pts.length ? pts[0].p : null;
  if (zt >= pts[pts.length - 1].z) return null;
  for (let i = 0; i < pts.length - 1; i++) {
    const a = pts[i], b = pts[i + 1];
    if (a.z <= zt && zt <= b.z) {
      const w = (zt - a.z) / (b.z - a.z);
      return a.p + w * (b.p - a.p);
    }
  }
  return null;
}

function indices(raw) {
  const levels = [];
  const seen = new Set();
  for (let l of raw) {
    if (l.p == null || !(l.p > 0)) continue;
    l = Object.assign({}, l);
    if (l.td == null && l.rh != null && l.t != null) {
      const e = esat(l.t) * Math.max(l.rh, 0.1) / 100.0;
      const ln = Math.log(Math.max(e, 1e-6) / 6.112);
      l.td = 243.5 * ln / (17.67 - ln);
    }
    if (l.wdir != null && l.wspd != null) {
      const rad = Math.PI * l.wdir / 180;
      l.u = -l.wspd * Math.sin(rad); l.v = -l.wspd * Math.cos(rad);
    }
    if (seen.has(l.p)) continue;
    seen.add(l.p);
    levels.push(l);
  }
  levels.sort((a, b) => b.p - a.p);
  if (levels.length < 5) return null;
  for (const l of levels) {
    if (l.t == null) { l.tv = null; continue; }
    const r = l.td != null ? mixingRatio(l.p, l.td) / 1000.0 : 0;
    l.tv = (l.t + 273.15) * (1 + 0.61 * r);
  }
  const sfc = levels[0];
  if (sfc.t == null || sfc.td == null) return null;
  const pLevels = levels.map(l => l.p);
  const out = {n_levels: levels.length, p_sfc: sfc.p, t_sfc: sfc.t, td_sfc: sfc.td};

  const sb = parcelProfile(sfc.p, sfc.t, sfc.td, pLevels);
  const r0 = mixingRatio(sfc.p, sfc.td) / 1000.0;
  const c1 = capeCin(levels, sb.prof, sfc.p, sb.plcl, r0);
  Object.assign(out, {cape_sb: c1.cape, cin_sb: c1.cin, lfc_p: c1.lfc, el_p: c1.el,
                      lcl_p: sb.plcl, lcl_t: sb.tlcl, lcl_z: heightAtP(levels, sb.plcl)});

  const low = levels.filter(l => l.p >= sfc.p - 100 && l.t != null && l.td != null);
  if (low.length) {
    const wt = low.reduce((s, l) => s + l.p, 0);
    const mlT = low.reduce((s, l) => s + l.t * l.p, 0) / wt;
    const mlTd = low.reduce((s, l) => s + l.td * l.p, 0) / wt;
    const ml = parcelProfile(sfc.p, mlT, mlTd, pLevels);
    const c2 = capeCin(levels, ml.prof, sfc.p, ml.plcl, mixingRatio(sfc.p, mlTd) / 1000.0);
    Object.assign(out, {cape_ml: c2.cape, cin_ml: c2.cin, ml_t: mlT, ml_td: mlTd});
  }

  let best = {cape: -1e9, cin: -1e9, p: null};
  const cands = levels.filter(l => l.p >= sfc.p - 300 && l.t != null && l.td != null).slice(0, 12);
  for (const l of cands) {
    const pr = parcelProfile(l.p, l.t, l.td, pLevels.filter(p => p <= l.p));
    const c = capeCin(levels, pr.prof, l.p, pr.plcl, mixingRatio(l.p, l.td) / 1000.0);
    if (c.cape > best.cape) best = {cape: c.cape, cin: c.cin, p: l.p};
  }
  if (best.p != null) Object.assign(out, {cape_mu: best.cape, cin_mu: best.cin, mu_p: best.p});

  const t500 = valueAtP(levels, 500, 't');
  const t500p = parcelAt(sb.prof, 500);
  if (t500 != null && t500p != null) { out.lifted_index = t500 - t500p; out.t500 = t500; }
  out.t500_parcel = t500p;

  const t850 = valueAtP(levels, 850, 't'), td850 = valueAtP(levels, 850, 'td');
  const t700 = valueAtP(levels, 700, 't'), td700 = valueAtP(levels, 700, 'td');
  const d850 = valueAtP(levels, 850, 'wdir'), d700 = valueAtP(levels, 700, 'wdir');
  const s850 = valueAtP(levels, 850, 'wspd'), s700 = valueAtP(levels, 700, 'wspd');
  const s500 = valueAtP(levels, 500, 'wspd');
  Object.assign(out, {t850, td850, t700, td700, wind850: s850, wind500: s500,
                      dir850: d850, dir500: valueAtP(levels, 500, 'wdir')});
  if ([t850, td850, t500, t700, td700].every(v => v != null)) {
    out.k_index = (t850 - t500) + td850 - (t700 - td700);
    out.total_totals = t850 + td850 - 2 * t500;
    out.cross_totals = td850 - t500;
    out.vertical_totals = t850 - t500;
  }
  if (out.total_totals != null && [d850, d700, s850, s700].every(v => v != null)) {
    const tt = out.total_totals;
    let sw = 12 * Math.max(td850, 0) + 20 * Math.max(tt - 49, 0);
    sw += 2 * Math.min(s850, 40) + Math.min(s700, 40);
    if (d850 >= 130 && d850 <= 250 && d700 >= 210 && d700 <= 310)
      sw += 125 * (Math.sin(Math.PI * (d700 - d850) / 180) + 0.2);
    out.sweat = sw;
  }
  if ([t850, td850, t500].every(v => v != null)) {
    const pr = parcelProfile(850, t850, td850, [850, 700, 600, 500]);
    const p5 = parcelAt(pr.prof, 500);
    if (p5 != null) out.showalter = t500 - p5;
  }

  let pw = 0, ok = true;
  for (let i = 0; i < levels.length - 1; i++) {
    const a = levels[i], b = levels[i + 1];
    if (a.td == null || b.td == null) { ok = false; break; }
    pw += 0.5 * (mixingRatio(a.p, a.td) / 1000 + mixingRatio(b.p, b.td) / 1000) * (a.p - b.p) * 100.0 / G;
  }
  out.precipitable_water = ok ? pw : null;
  out.pw = out.precipitable_water;

  const lapse = (p1, p2) => {
    const t1 = valueAtP(levels, p1, 't'), t2 = valueAtP(levels, p2, 't');
    const z1 = heightAtP(levels, p1), z2 = heightAtP(levels, p2);
    if ([t1, t2, z1, z2].some(v => v == null) || Math.abs(z2 - z1) < 1) return null;
    return (t1 - t2) / (z2 - z1) * 1000.0;
  };
  out.lapse_850_500 = lapse(850, 500);
  out.lapse_700_500 = lapse(700, 500);
  out.lapse_sfc_700 = lapse(sfc.p, 700);

  const zSfc = heightAtP(levels, sfc.p);
  out.shear_0_6km = out.shear_0_3km = out.shear_0_1km = null;
  if (zSfc != null) {
    for (const [km, key] of [[6, 'shear_0_6km'], [3, 'shear_0_3km'], [1, 'shear_0_1km']]) {
      const pt = pAtHeight(levels, zSfc + 1000 * km);
      if (pt != null) out[key] = shear(levels, sfc.p, pt);
    }
  }

  let fz = null;
  for (let i = 0; i < levels.length - 1; i++) {
    const a = levels[i], b = levels[i + 1];
    if (a.t == null || b.t == null) continue;
    if (a.t >= 0 && b.t < 0) {
      const w = a.t / (a.t - b.t);
      const za = a.z != null ? a.z : heightAtP(levels, a.p);
      const zb = b.z != null ? b.z : heightAtP(levels, b.p);
      if (za != null && zb != null) fz = za + w * (zb - za);
      break;
    }
  }
  out.freezing_level = fz;
  out.rh_sfc = rhFromTd(sfc.t, sfc.td);
  out.mixr_sfc = mixingRatio(sfc.p, sfc.td);
  out.dd_700 = (t700 != null && td700 != null) ? t700 - td700 : null;
  out.dd_850 = (t850 != null && td850 != null) ? t850 - td850 : null;
  out.dd_500 = t500 != null ? t500 - valueAtP(levels, 500, 'td') : null;
  return out;
}

if (typeof module !== 'undefined') module.exports = {indices};
