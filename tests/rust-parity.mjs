import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import { mod, signed, angularDistance, lahiriApprox, zodiacLongitude } from '../astro/core.mjs';

import { natalAspects, selectHouseSystem, houseOf, tropicalHouses } from '../astro/natal.mjs';

const file = new URL('../rust/target/wasm32-unknown-unknown/release/astra_core.wasm', import.meta.url);
const { instance } = await WebAssembly.instantiate(await readFile(file), {});
const wasm = instance.exports;
const angles = [-720, -360, -180, -0.001, -0, 0, 0.001, 29.999, 30, 179.999, 180, 359.999, 360, 720];
for (let i = 0; i < 256; i++) angles.push(((i * 7919) % 144001 - 72000) / 100);
const dates = ['1900-01-01T00:00:00Z', '1950-06-15T12:00:00Z', '2000-01-01T12:00:00Z', '2050-06-15T00:00:00Z', '2100-12-31T23:59:59Z'].map(v => new Date(v));

let comparisons = 0;
function close(actual, expected) {
  assert.ok(Number.isFinite(actual) && Number.isFinite(expected));
  assert.ok(Math.abs(actual - expected) <= 1e-10, `${actual} != ${expected}`);
  comparisons++;
}

test('experimental ABI and angular parity', () => {
  assert.equal(wasm.astra_abi_version(), 1);
  for (const a of angles) {
    for (const period of [1, 30, 360]) close(wasm.astra_mod(a, period), mod(a, period));
    close(wasm.astra_signed(a), signed(a));
    for (const b of angles) close(wasm.astra_angular_distance(a, b), angularDistance(a, b));
  }
});

test('legacy zodiac and approximate Lahiri parity 1900–2100', () => {
  for (const date of dates) {
    close(wasm.astra_lahiri_approx(date.getTime()), lahiriApprox(date));
    for (const a of angles) {
      close(wasm.astra_zodiac_longitude(a, date.getTime(), 0), zodiacLongitude(a, date, 'tropical'));
      close(wasm.astra_zodiac_longitude(a, date.getTime(), 1), zodiacLongitude(a, date, 'sidereal'));
    }
  }
  assert.ok(Number.isNaN(wasm.astra_zodiac_longitude(0, 0, 2)));
  console.log(`ASTRA Rust/WASM numeric comparisons: ${comparisons}`);
});


test('R2.1: natal aspect selection and rounded orbs match legacy JS', () => {
  const cases = [-720, -360, -180, -0.005, 0, 0.005, 29.999, 30, 45, 59.995,
    60, 75, 90, 105, 120, 150, 180, 359.995, 360, 720];
  for (let i = 0; i < 128; i++) cases.push(((i * 7919) % 144001 - 72000) / 100);
  const names = ['Conjonction', 'Sextile', 'Carré', 'Trigone', 'Opposition'];
  let checked = 0;
  function compare(a, b, limit) {
    const matches = natalAspects({ Sun: a, Mars: b }, limit);
    const expected = matches.length === 0 ? -1 :
      names.indexOf(matches[0].aspect) * 10000 + Math.round(matches[0].orb * 100);
    assert.equal(wasm.astra_natal_aspect(a, b, limit), expected, JSON.stringify({ a, b, limit }));
    checked++;
  }
  for (const a of cases) for (const b of cases) {
    for (const limit of [0, 5, 15, 30]) compare(a, b, limit);
  }
  for (const angle of [0, 60, 90, 120, 180]) {
    for (const offset of [-5.000000001, -5, -4.999999999, -0.005, 0, 0.005,
      4.999999999, 5, 5.000000001]) compare(0, angle + offset, 5);
  }
  for (const invalid of [NaN, Infinity, -Infinity, -1]) {
    assert.equal(wasm.astra_natal_aspect(0, 60, invalid), -2);
  }
  assert.equal(wasm.astra_natal_aspect(NaN, 60, 5), -2);
  assert.equal(wasm.astra_natal_aspect(Number.MAX_VALUE, -Number.MAX_VALUE, 5), -2);
  console.log(`ASTRA R2.1 pair comparisons: ${checked}`);
});


test('R2.2: equal and whole-sign cusps and house membership match legacy JS', () => {
  const cases = angles.map(a => mod(a));
  for (let i = 0; i < 12; i++) {
    for (const offset of [-1e-8, 0, 1e-8]) cases.push(mod(i * 30 + offset));
  }
  let checked = 0;
  for (const asc of cases) for (const [mode, system] of [[0, 'equal'], [1, 'whole']]) {
    const expected = selectHouseSystem({ ascendant: asc, midheaven: 123 }, system);
    const positions = [0, 180, 359.999];
    for (const [index, cusp] of expected.cusps.entries()) {
      assert.equal(wasm.astra_house_cusp(asc, mode, index + 1), cusp,
        JSON.stringify({ asc, system, index }));
      checked++;
      for (const offset of [-1e-8, 0, 1e-8]) positions.push(mod(cusp + offset));
    }
    for (const position of positions) {
      assert.equal(wasm.astra_house_of(asc, mode, position),
        houseOf(position, expected.cusps) ?? 0, JSON.stringify({ asc, system, position }));
      checked++;
    }
  }
  assert.ok(Number.isNaN(wasm.astra_house_cusp(0, 0, 0)));
  assert.ok(Number.isNaN(wasm.astra_house_cusp(0, 0, 13)));
  assert.ok(Number.isNaN(wasm.astra_house_cusp(0, 2, 1)));
  assert.ok(Number.isNaN(wasm.astra_house_cusp(360, 0, 1)));
  assert.ok(Number.isNaN(wasm.astra_house_cusp(NaN, 0, 1)));
  assert.equal(wasm.astra_house_of(0, 0, Infinity), 0);
  assert.equal(wasm.astra_house_of(0, 2, 0), 0);
  console.log(`ASTRA R2.2 cusp and membership comparisons: ${checked}`);
});


test('Placidus, ASC and MC agree with the existing JS engine across dates and latitudes', () => {
  const fixtures = [
    ['2006-08-22T07:23:00Z', 43.6045, 1.444, 5.4144312391291],
    ['1994-05-12T16:40:00Z', 48.85, 2.35, 8.014798919353073],
    ['2026-01-01T12:00:00Z', 40.7, -74, 18.743671574307402],
    ['2000-06-01T00:00:00Z', -35, 149, 16.65213287099461],
    ['1900-01-01T00:00:00Z', 0, 0, 0],
    ['2100-12-31T23:59:59Z', 66.55, -179.999, 23.999],
  ];
  // Deterministic regression grid across the supported civil date range.
  const epochs = [
    '1900-01-01T00:00:00Z',
    '1950-06-15T12:00:00Z',
    '2000-01-01T12:00:00Z',
    '2026-01-01T12:00:00Z',
    '2050-06-15T00:00:00Z',
    '2100-12-31T23:59:59Z',
  ];
  for (let i = 0; i < 128; i++) {
    const latitude = ((i * 3719) % 13311) / 100 - 66.55;
    const longitude = ((i * 7919) % 36000) / 100 - 180;
    const gast = ((i * 1597) % 24000) / 1000;
    fixtures.push([epochs[i % epochs.length], latitude, longitude, gast]);
  }
  for (const lat of [-89.999, -78, -66.56, 66.56, 78, 89.999]) {
    fixtures.push(['2026-01-01T12:00:00Z', lat, 15, 18.7436715743]);
  }

  let checked = 0;
  let placidus = 0;
  let fallbacks = 0;
  const angularDelta = (a, b) => Math.abs(mod(a - b + 180, 360) - 180);
  for (const [iso, lat, lon, gast] of fixtures) {
    const date = new Date(iso);
    const expected = tropicalHouses(date, lat, lon, gast);
    const args = [date.getTime(), lat, lon, gast];
    const expectedValues = [
      expected.ascendant,
      expected.midheaven,
      ...expected.cusps,
      expected.polarFallback ? 1 : 0,
    ];
    expectedValues.forEach((value, field) => {
      const actual = wasm.astra_tropical_house_value(...args, field);
      assert.ok(Number.isFinite(actual), JSON.stringify({ iso, lat, lon, gast, field, actual }));
      if (field === 14) {
        assert.equal(actual, value, JSON.stringify({ iso, lat, lon, gast, field }));
      } else {
        assert.ok(
          angularDelta(actual, value) <= 2e-6,
          JSON.stringify({ iso, lat, lon, gast, field, actual, expected: value }),
        );
      }
      checked++;
    });
    if (expected.polarFallback) fallbacks++;
    else placidus++;
  }

  const epoch = Date.parse('2026-01-01T12:00:00Z');
  for (const invalid of [
    [NaN, 0, 0, 12, 0],
    [epoch + 0.5, 0, 0, 12, 0],
    [epoch, 90, 0, 12, 0],
    [epoch, 0, 181, 12, 0],
    [epoch, 0, 0, Infinity, 0],
    [epoch, 0, 0, 12, 15],
  ]) {
    assert.ok(Number.isNaN(wasm.astra_tropical_house_value(...invalid)));
  }
  assert.ok(placidus > 0 && fallbacks > 0);
  console.log(\`ASTRA Rust/JS house geometry: \${checked} comparisons (\${placidus} Placidus, \${fallbacks} polar fallback cases)\`);
});
