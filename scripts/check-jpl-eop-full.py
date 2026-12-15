"""Full official snapshot: independently check each source row and Rust samples."""
import csv
import collections
import hashlib
import json
import datetime as dt
import math
import sys
from pathlib import Path

import erfa

if not __debug__:
    raise RuntimeError("Scientific oracle assertions must be enabled")

raw, normalized, results = map(Path, sys.argv[1:])
pin = json.loads(normalized.with_name("source.json").read_text())
raw_bytes = raw.read_bytes()
normalized_bytes = normalized.read_bytes()
assert len(raw_bytes) == pin["raw_bytes"]
assert hashlib.sha256(raw_bytes).hexdigest() == pin["raw_sha256"]
assert hashlib.sha512(raw_bytes).hexdigest() == pin["raw_sha512"]
assert len(normalized_bytes) == pin["normalized_bytes"]
assert hashlib.sha256(normalized_bytes).hexdigest() == pin["normalized_sha256"]
assert json.loads(normalized.with_suffix(".provenance.json").read_text()) == {
    "schema": "astra-eop-v1",
    "version": pin["version"],
    "source": pin["source"],
    "raw_sha256": pin["raw_sha256"],
    "normalized_sha256": pin["normalized_sha256"],
    "rows": pin["populated_rows"],
}
# Independent fixed-width extraction, using USNO's documented 1-based columns.
columns = [(19, 27), (28, 36), (38, 46), (47, 55),
           (59, 68), (69, 78), (98, 106), (107, 115),
           (117, 125), (126, 134), (80, 86), (87, 93)]
source = {}
dates = []
for line in raw.read_text(encoding="ascii").splitlines():
    if not line.strip():
        continue
    day = int(float(line[7:15]))
    dates.append(day)
    if not line[15:].strip():
        continue
    fields = [line[i-1:j].strip() for i, j in columns]
    source[day] = [str(day), line[16], line[57], line[95:96].strip(), *fields]
assert len(dates) == len(set(dates)) == 20123
assert dates[0] == 41684 and dates == list(range(dates[0], dates[-1]+1))
with normalized.open() as f:
    version = f.readline().strip()
    assert version == "astra-eop-v1," + pin["version"]
    rows = list(csv.reader(f))
assert rows == list(source.values()), "normalization lost or changed source fields"
assert len(rows) == pin["populated_rows"] == 20073
assert min(source) == pin["first_mjd"] == 41684
assert max(source) == pin["last_populated_mjd"] == 61756
assert dates[-1] == pin["last_source_mjd"] == 61806
assert len(dates)-len(rows) == pin["date_only_placeholders"] == 50
print(f"Full EOP source: {len(dates)} dates, {len(rows)} populated rows; "
      f"MJD {min(source)}..{max(source)}, {len(dates)-len(rows)} empty dates PASS")

def tai(day):
    y, m, d, _ = erfa.jd2cal(2400000.5, float(day))
    return float(erfa.dat(y, m, d, 0))

def compare(expected, actual, tol=1e-10):
    assert (expected is None) == (actual == "-"), (expected, actual)
    if expected is not None:
        assert math.isfinite(float(actual)) and abs(float(actual)-expected) <= tol, (expected, actual)

# The Rust UTC contract is confirmed only before 2027-01-01. Do not
# silently extrapolate future leap offsets just because EOP predictions exist.
utc_end = (dt.date(2027, 1, 1)-dt.date(1858, 11, 17)).days
expected_keys = {(day, ms) for day in source for ms in (0, 43200000)}
seen = set()
valid = refused = 0
refusals = collections.Counter()
max_ut1_delta = 0.
with results.open() as f:
    for row in csv.reader(f):
        day, ms = map(int, row[:2])
        key = day, ms
        assert key in expected_keys and key not in seen, key
        seen.add(key)
        if ms and day+1 not in source:
            expected = "Coverage" if day == max(source) else "Gap"
            assert row[2:] == [expected], row
            refusals[expected] += 1
            refused += 1
            continue
        if day >= utc_end or (ms and day+1 >= utc_end):
            assert row[2:] == ["UnknownUtcOffset"], row
            refusals["UnknownUtcOffset"] += 1
            refused += 1
            continue
        left = source[day]
        right = source[day+1] if ms else left
        assert len(row) == 24 and list(map(int, row[2:4])) == [day, day+bool(ms)], row
        leap = tai(day+1)-tai(day) if ms else 0
        fraction = ms/1000/(86400+leap)
        dut = None
        for i, flag in enumerate((1, 1, 2, 3, 3, 2)):
            j = 4+2*i
            if not left[j] or not right[j]:
                assert row[4+3*i:7+3*i] == ["-"]*3, row
                continue
            a, b = float(left[j]), float(right[j])
            value = a+(b-a-(leap if i == 2 else 0))*fraction
            err = max(float(left[j+1]), float(right[j+1])) if left[j+1] and right[j+1] else None
            try:
                compare(value, row[4+3*i])
            except AssertionError as exc:
                raise AssertionError((key, "parameter", i, value, row[4+3*i])) from exc
            compare(err, row[5+3*i])
            quality = "Predicted" if "P" in (left[flag], right[flag]) else "Observed"
            assert row[6+3*i] == quality, row
            if i == 2:
                dut = value
        assert dut is not None
        civil = dt.datetime.fromtimestamp(((day-40587)*86400000+ms)/1000, dt.timezone.utc)
        utc = erfa.dtf2d("UTC", civil.year, civil.month, civil.day, civil.hour, civil.minute, 0.)
        u, v = erfa.utcut1(*utc, dut)
        reference_ut1 = (u-2451545.)*86400+v*86400
        compare(reference_ut1, row[22], 8e-6)
        max_ut1_delta = max(max_ut1_delta, abs(float(row[22])-reference_ut1))
        compare(None if ms or not left[9] else float(left[9]), row[23])
        valid += 1
assert seen == expected_keys
assert valid == 39443 and refused == 703
assert refusals == {"UnknownUtcOffset": 702, "Coverage": 1}
names = ("xp", "yp", "dut1", "dx", "dy", "lod")
report = {
    "version": pin["version"],
    "raw_sha256": pin["raw_sha256"],
    "normalized_sha256": pin["normalized_sha256"],
    "source_dates": len(dates),
    "normalized_rows": len(source),
    "date_only_placeholders": len(dates)-len(source),
    "first_mjd": min(source),
    "last_populated_mjd": max(source),
    "missing_fields": {name: sum(not row[4+2*i] for row in rows)
                       for i, name in enumerate(names)},
    "missing_errors": {name: sum(bool(row[4+2*i]) and not row[5+2*i] for row in rows)
                       for i, name in enumerate(names)},
    "rows_with_prediction_flag": sum("P" in row[1:4] for row in rows),
    "valid_samples": valid,
    "refusals": dict(refusals),
    "max_ut1_delta_seconds": max_ut1_delta,
}
normalized.with_name("report.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
print(f"Full EOP maximum UT1 difference: {max_ut1_delta:.12g} s")
print(f"Full EOP: {len(dates)} source dates, {len(source)} Bulletin A rows, "
      f"{len(dates)-len(source)} date-only placeholders; "
      f"{valid} valid and {refused} explicit refusals PASS")
