const fs = require('fs');
const ROOT = '/workspace/cloudburst-tvm';
const m = JSON.parse(fs.readFileSync(ROOT + '/docs/model.json'));
const rec = JSON.parse(fs.readFileSync(ROOT + '/docs/record.json'));
const val = (row, f) => (row[f] === null || row[f] === undefined) ? m.feature_medians[f] : row[f];
function predict(row) {
  let raw = m.init;
  for (const t of m.trees) {
    let n = 0;
    while (t.l[n] !== -1) {
      const f = m.features[t.f[n]];
      n = (val(row, f) <= t.t[n]) ? t.l[n] : t.r[n];
    }
    raw += m.learning_rate * t.v[n];
  }
  return 100 / (1 + Math.exp(-raw));
}
for (const stamp of ['2025-11-23T00:00Z', '2025-11-23T12:00Z', '2025-11-23T23:00Z']) {
  const i = rec.rows.findIndex(r => r.t === stamp);
  if (i < 0) { console.log(stamp, 'not in record'); continue; }
  const row = {};
  rec.features.forEach((f, k) => { row[f] = rec.rows[i].f[k]; });
  console.log(stamp, predict(row).toFixed(2) + '%');
}
