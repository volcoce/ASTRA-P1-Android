// Research-only comparison using the active Astronomy Engine 2.1.19 formulas.
import * as Astronomy from 'astronomy-engine';
import { readFileSync } from 'node:fs';

const bodies = new Map([
  [10, 'Sun'], [301, 'Moon'], [199, 'Mercury'], [299, 'Venus'],
  [4, 'Mars'], [5, 'Jupiter'], [6, 'Saturn'], [7, 'Uranus'],
  [8, 'Neptune'], [9, 'Pluto'],
]);
const lines = readFileSync(process.argv[2], 'utf8').trimEnd().split('\n');
for (const [index, line] of lines.entries()) {
  const [id, tt] = line.split(',').map(Number);
  const body = bodies.get(id);
  if (!body || !Number.isFinite(tt)) throw new Error('Invalid matrix input');
  // TT day number relative to J2000, not UT or a civil Date.
  const time = Astronomy.AstroTime.FromTerrestrialTime(tt / 86400);
  if (Math.abs(time.tt * 86400 - tt) > 2e-6) throw new Error('TT mismatch');
  let lon, lat;
  if (body === 'Moon') {
    ({ lon, lat } = Astronomy.EclipticGeoMoon(time));
  } else {
    ({ elon: lon, elat: lat } = Astronomy.Ecliptic(Astronomy.GeoVector(body, time, true)));
  }
  if (![lon, lat].every(Number.isFinite)) throw new Error('Nonfinite direction');
  console.log([index, id, tt, lon, lat].join(','));
}
