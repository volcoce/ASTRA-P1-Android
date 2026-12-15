import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { angularDistance } from '../astro/core.mjs';
import { moonPhase, tropicalLongitude } from '../astro/runtime.mjs';

const intervals = 1024n;
const min = -2208988800000n;
const max = 4133980799999n;
const tolerance = 1e-7;

test('native Ephemeris longitude parity across the UTC contract', () => {
  const run = spawnSync('cargo', [
    'run', '--quiet', '--release', '--locked', '--example', 'analytical_ephemeris_probe'
  ], {
    cwd: fileURLToPath(new URL('../rust/', import.meta.url)),
    encoding: 'utf8',
    maxBuffer: 1024 * 1024,
    timeout: 120000
  });
  assert.ifError(run.error);
  assert.equal(run.status, 0, run.stderr);
  console.log(run.stderr.trim());
  const rows = run.stdout.trim().split(/\r?\n/);
  assert.equal(rows.length, Number(intervals) + 1);
  const errors = [[], [], []];
  for (const [index, row] of rows.entries()) {
    const values = row.split(',');
    assert.equal(values.length, 4);
    const ms = min + (max - min) * BigInt(index) / intervals;
    assert.equal(values[0], String(ms));
    const at = new Date(Number(ms));
    const expected = [tropicalLongitude('Sun', at), tropicalLongitude('Moon', at), moonPhase(at)];
    for (let body = 0; body < expected.length; body++) {
      const actual = Number(values[body + 1]);
      assert.ok(Number.isFinite(actual) && actual >= 0 && actual < 360);
      const error = angularDistance(actual, expected[body]);
      assert.ok(error <= tolerance, at.toISOString() + ' output ' + body + ': ' + error);
      errors[body].push(error * 3600);
    }
  }
  for (const [index, name] of ['Sun', 'Moon', 'Phase'].entries()) {
    const sorted = errors[index].sort((a, b) => a - b);
    const rms = Math.sqrt(sorted.reduce((sum, error) => sum + error * error, 0) / sorted.length);
    console.log('Ephemeris ' + name + ' JS/native residuals (arcsec): median=' +
      sorted[Math.floor(sorted.length / 2)].toExponential(6) +
      ' P95=' + sorted[Math.ceil(sorted.length * 0.95) - 1].toExponential(6) +
      ' max=' + sorted.at(-1).toExponential(6) + ' RMS=' + rms.toExponential(6));
  }
  console.log('Ephemeris native/JS comparisons: ' + rows.length * 3);
});
