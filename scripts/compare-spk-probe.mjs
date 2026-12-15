// Diagnostic: shared legacy frame/time model, geometric Sun and Moon only.
import { readFileSync } from 'node:fs';
import { angularDistance, mod } from '../astro/core.mjs';
import { moonPhase, tropicalLongitude } from '../astro/runtime.mjs';
const paths = process.argv.slice(2);
if (paths.length !== 2) throw Error('Expected DE440s and DE442s state CSVs');
const read = path => readFileSync(path, 'utf8').trim().split(/\r?\n/).map(line => line.split(',').map(Number));
const sets = paths.map(read);
for (let n = 0; n < sets.length; n++) {
  const values = sets[n];
  if (values.length !== 2570) throw Error('Missing samples');
  const errors = {10: [], 301: []};
  for (const [ms, , id, , , , , , , lon] of values) {
    if (!Object.hasOwn(errors, id)) continue;
    const at = new Date(ms);
    const moon = tropicalLongitude('Moon', at);
    // MoonPhase uses the non-aberrated Sun convention.
    const expected = id === 301 ? moon : mod(moon - moonPhase(at));
    errors[id].push(angularDistance(lon, expected) * 3600);
  }
  for (const [id, residuals] of Object.entries(errors)) {
    if (residuals.length !== 257 || residuals.some(x => !Number.isFinite(x))) throw Error('Invalid sample');
    residuals.sort((a,b) => a-b);
    console.log(paths[n], 'legacy geometric diagnostic', id, 'median/P95/max arcsec', residuals[128], residuals[244], residuals.at(-1));
  }
}
const differences = new Map();
for (const [i, a] of sets[0].entries()) {
  const b = sets[1][i];
  if (a.slice(0,3).some((v,j) => v !== b[j])) throw Error('Mismatched epochs or targets');
  const id = a[2];
  const error = angularDistance(a[9], b[9]) * 3600;
  if (!Number.isFinite(error)) throw Error('Invalid difference');
  differences.set(id, Math.max(differences.get(id) ?? 0, error));
}
console.log('DE440s vs DE442s max geometric longitude differences (arcsec)', Object.fromEntries(differences));
