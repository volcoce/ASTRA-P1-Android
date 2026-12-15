import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { angularDistance } from '../astro/core.mjs';
import { moonPhase, tropicalLongitude } from '../astro/runtime.mjs';

const rows = filename => readFileSync(new URL('./fixtures/' + filename, import.meta.url), 'utf8')
  .trim().split(/\r?\n/).slice(1).map(line => line.split(','));
const radians = degrees => degrees * Math.PI / 180;
const degrees = value => value * 180 / Math.PI;
function sexagesimal(value) {
  const [whole, minutes, seconds] = value.replace(/^[+-]/, '').split(':').map(Number);
  return (value.startsWith('-') ? -1 : 1) * (whole + minutes / 60 + seconds / 3600);
}
// Reference conversion from the published apparent equatorial coordinates.
// The mean-obliquity approximation limits the fidelity of this initial oracle.
function referenceLongitude(ms, ra, dec) {
  const days = (ms - 946728000000) / 86400000;
  const epsilon = radians(23.439 - 0.00000036 * days);
  const a = radians(15 * sexagesimal(ra));
  const b = radians(sexagesimal(dec));
  const longitude = degrees(Math.atan2(Math.sin(a) * Math.cos(epsilon) +
    Math.tan(b) * Math.sin(epsilon), Math.cos(a)));
  return (longitude + 360) % 360;
}

test('DE405 sample: derived reference values and current JS longitude baseline', () => {
  const positions = rows('de405-2026-positions.csv');
  assert.equal(positions.length, 8);
  const max = {Sun: 0, Moon: 0};
  for (const [day, rawMs, sunRa, sunDec, moonRa, moonDec, sun, moon] of positions) {
    const ms = Number(rawMs);
    assert.equal(ms, Date.parse(day + 'T00:00:00Z'));
    for (const [body, ra, dec, rawExpected] of [
      ['Sun', sunRa, sunDec, sun], ['Moon', moonRa, moonDec, moon]
    ]) {
      const expected = Number(rawExpected);
      assert.ok(angularDistance(referenceLongitude(ms, ra, dec), expected) <= 1e-8);
      const error = angularDistance(tropicalLongitude(body, new Date(ms)), expected) * 3600;
      max[body] = Math.max(max[body], error);
      // This is a fixed sample regression limit, not a universal error guarantee.
      assert.ok(error < 10, body + ' ' + day + ': ' + error + ' arcsec');
    }
  }
  console.log('Legacy JS DE405 sample max error (arcsec):', max);
});

test('DE405 sample: all four published phase-angle events match legacy JS', () => {
  const phases = rows('de405-2026-phases.csv');
  assert.equal(phases.length, 4);
  for (const [date, rawMs, rawPhase] of phases) {
    const ms = Number(rawMs);
    assert.equal(ms, Date.parse(date));
    const error = angularDistance(moonPhase(new Date(ms)), Number(rawPhase)) * 3600;
    // Publication is rounded to a minute; allow the corresponding angular residual.
    assert.ok(error <= 60, date + ': ' + error + ' arcsec');
  }
});

test('legacy golden fixture remains tied to the active JS engine', () => {
  const values = rows('legacy-ephemeris-positions.csv');
  assert.equal(values.length, 12);
  for (const [date, rawMs, sun, moon, phase] of values) {
    const ms = Number(rawMs);
    assert.equal(ms, Date.parse(date));
    const at = new Date(ms);
    for (const [actual, expected] of [
      [tropicalLongitude('Sun', at), sun],
      [tropicalLongitude('Moon', at), moon],
      [moonPhase(at), phase],
    ]) {
      assert.ok(angularDistance(actual, Number(expected)) <= 1e-7, date);
    }
  }
});
