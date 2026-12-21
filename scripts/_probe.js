const fs = require('fs');
const ROOT = '/workspace/cloudburst-tvm';
const m = JSON.parse(fs.readFileSync(ROOT + '/docs/model.json'));
const rec = JSON.parse(fs.readFileSync(ROOT + '/docs/record.json'));
const i = rec.rows.findIndex(r => r.t === '2025-11-23T00:00Z');
const row = {};
rec.features.forEach((f, k) => { row[f] = rec.rows[i].f[k]; });
const val = f => (row[f] === null || row[f] === undefined) ? m.feature_medians[f] : row[f];
let raw = m.init;
for (const t of m.trees) {
  let n = 0;
  while (t.l[n] !== -1) {
    const f = m.features[t.f[n]];
    n = (val(f) <= t.t[n]) ? t.l[n] : t.r[n];
  }
  raw += m.learning_rate * t.v[n];
}
console.log('record.json row:', i, 'js probability:', (100 / (1 + Math.exp(-raw))).toFixed(2) + '%');
console.log('nulls in row:', rec.features.filter(f => row[f] === null).length);
