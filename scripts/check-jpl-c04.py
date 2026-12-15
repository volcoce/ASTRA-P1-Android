"""Offline paired C04 interpolation study (same combined solution, not truth)."""
import argparse
import csv
import datetime as dt
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import warnings

import erfa

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "tests/fixtures/jpl-c04/2026-12-16"
MANIFEST_BLOB = "6fd8a912f652c5cd95d567e9e2739658edbac9ed"
EPOCH = dt.date(1858, 11, 17)
FIELDS = ("xp", "yp", "ut1", "dx", "dy", "xp_rate", "yp_rate", "lod")
UNITS = ("uas", "uas", "us", "uas", "uas", "uas/day", "uas/day", "us")
EXPECTED = {0: (37665, 61359, 23695), 12: (45700, 61359, 15660)}
METHODS = ("linear", "lagrange4")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_checked(path, size, digest):
    require(path.is_file() and path.stat().st_size == size, f"source size: {path}")
    require(0 < size <= 10_000_000, "source size domain")
    with path.open("rb") as stream:
        raw = stream.read(size + 1)
    require(len(raw) == size and hashlib.sha256(raw).hexdigest() == digest,
            f"source SHA-256: {path}")
    return raw


def verify_archive():
    path = ARCHIVE / "source.json"
    require(path.is_file() and path.stat().st_size == 3695, "manifest size")
    manifest = path.read_bytes()
    blob = hashlib.sha1(f"blob {len(manifest)}\0".encode() + manifest).hexdigest()
    require(blob == MANIFEST_BLOB, "manifest Git blob mismatch")
    meta = json.loads(manifest)
    require(meta["schema"] == "astra-c04-source-v1" and
            meta["model"] == "IERS C04 20u24 IAU2000A dX/dY", "manifest version")
    require(set(meta["files"]) == {"c04-0h.txt", "c04-12h.txt", "metadata-0h.txt",
                                    "metadata-12h.txt", "producer-readme.txt"}, "manifest inventory")
    sources = {name: read_checked(ARCHIVE / name, info["bytes"], info["sha256"])
               for name, info in meta["files"].items()}
    return meta, sources


def parse(raw, hour, info):
    rows = {}
    headers = []
    previous = None
    for line in raw.decode("ascii").splitlines():
        if line.startswith("#"):
            require(previous is None, "header after data")
            headers.append(line)
            continue
        if not line.strip():
            continue
        cols = line.split()
        require(len(cols) == 21, "C04 column count")
        year, month, day, hh = map(int, cols[:4])
        mjd = (dt.date(year, month, day) - EPOCH).days
        require(hh == hour and float(cols[4]) == mjd + hour/24, "calendar/MJD/hour")
        require(previous is None or mjd == previous+1, "duplicate, gap or unordered row")
        values = tuple(map(float, cols[5:13]))
        errors = tuple(map(float, cols[13:21]))
        require(all(math.isfinite(x) for x in values+errors), "nonfinite C04 field")
        require(all(x >= 0 for x in errors), "negative formal error")
        require(all(abs(x) <= 10 for x in values), "C04 physical unit/domain guard")
        rows[mjd] = (values, errors)
        previous = mjd
    require(headers == info["header"], "source header mismatch")
    header = " ".join(headers)
    require("ITRF 2020" in header and f"{hour}h UTC" in header
            and "UT1-UTC(s)" in header and 'dX(")' in header and 'dY(")' in header,
            "source frame/unit/epoch convention")
    first, last, count = EXPECTED[hour]
    require(len(rows) == count == info["rows"] and min(rows) == first and max(rows) == last,
            "pinned C04 coverage mismatch")
    return rows


@lru_cache(maxsize=None)
def tai_offset(mjd):
    date = EPOCH + dt.timedelta(days=mjd)
    require(dt.date(1972,1,1) <= date <= dt.date(2026,12,31), "unconfirmed UTC offset")
    with warnings.catch_warnings():
        warnings.simplefilter("error", erfa.ErfaWarning)
        offset = float(erfa.dat(date.year, date.month, date.day, 0.0))
    require(math.isfinite(offset) and offset == int(offset), "post-1972 UTC offset")
    return offset


def coordinates(day, nodes):
    # SI seconds relative to the UTC midnight at the target date;
    # all dates in this study are after 1972. At UTC noon the offset
    # equals the midnight offset; leap changes occur at day boundaries.
    offset = tai_offset(day)
    return [(d-day)*86400 + tai_offset(d)-offset for d in nodes]


def lagrange_weights(xs, target):
    require(len(xs) >= 2 and len(set(xs)) == len(xs), "invalid interpolation nodes")
    require(min(xs) <= target <= max(xs), "extrapolation forbidden")
    return [math.prod((target-xj)/(xi-xj) for j,xj in enumerate(xs) if j != i)
            for i,xi in enumerate(xs)]


def interpolate(day, nodes, daily):
    require(all(d in daily for d in nodes), "missing interpolation nodes")
    xs = coordinates(day, nodes)
    weights = lagrange_weights(xs, 43200)
    # Interpolate UT1-TAI, then restore target's TAI-UTC. All other
    # columns are ordinary regularized parameters in their source units.
    transformed = []
    for d in nodes:
        values = list(daily[d][0])
        values[2] -= tai_offset(d)
        transformed.append(values)
    result = [math.fsum(w*v[i] for w,v in zip(weights, transformed))
              for i in range(len(FIELDS))]
    result[2] += tai_offset(day)
    return result


def percentile(sorted_values, p):
    require(bool(sorted_values) and 0 <= p <= 1, "quantile domain")
    index = (len(sorted_values)-1)*p
    lo = int(index)
    hi = min(lo+1, len(sorted_values)-1)
    return sorted_values[lo] + (index-lo)*(sorted_values[hi]-sorted_values[lo])


def summarize(pairs):
    values = [value for _,value in pairs]
    absolute = sorted(map(abs, values))
    worst = max(pairs, key=lambda x: abs(x[1]))
    return {"count": len(values), "bias": statistics.fmean(values),
            "rms": math.sqrt(statistics.fmean(v*v for v in values)),
            "median_abs": percentile(absolute, .5),
            "p95_abs": percentile(absolute, .95), "p99_abs": percentile(absolute, .99),
            "max_abs": abs(worst[1]), "max_signed": worst[1],
            "max_date": (EPOCH+dt.timedelta(days=worst[0])).isoformat()}


def groups(day, nodes):
    date = EPOCH + dt.timedelta(days=day)
    group = ("1984-1993" if date.year < 1994 else "1994-2020" if date.year < 2021
             else "2021-2024" if date.year < 2025 else "2025-2026")
    result = ["all", group]
    if tai_offset(day) != tai_offset(day+1):
        result.append("leap_day")
    if len({tai_offset(d) for d in nodes}) > 1:
        result.append("leap_stencil")
    else:
        result.append("nonleap_stencil")
    return result


def study(daily, noon, dest, meta):
    buckets = {}
    errors = {"0h": [[] for _ in FIELDS], "12h": [[] for _ in FIELDS]}
    covered = []
    skipped = []
    dest.mkdir(parents=True, exist_ok=True)
    with (dest/"residuals.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["date", "mjd_noon", "leap_stencil"] +
                        [f"{m}_{f}_{u}" for m in METHODS for f,u in zip(FIELDS,UNITS)] +
                        [f"formal_12h_{f}_{u}" for f,u in zip(FIELDS,UNITS)])
        for day, (target, formal) in noon.items():
            nodes = (day-1,day,day+1,day+2)
            if not all(d in daily for d in nodes):
                skipped.append(day)
                continue
            covered.append(day)
            predicted = [interpolate(day, nodes[1:3], daily), interpolate(day,nodes,daily)]
            residuals = [[(value-ref)*1e6 for value,ref in zip(method,target)]
                         for method in predicted]
            require(all(math.isfinite(v) for row in residuals for v in row), "nonfinite residual")
            categories = groups(day,nodes)
            writer.writerow([(EPOCH+dt.timedelta(days=day)).isoformat(), f"{day}.5",
                             int("leap_stencil" in categories)] +
                            [f"{v:.12g}" for row in residuals for v in row] +
                            [f"{v*1e6:.12g}" for v in formal])
            for i,(err0,err12) in enumerate(zip(daily[day][1],formal)):
                errors["0h"][i].append(err0*1e6)
                errors["12h"][i].append(err12*1e6)
            for category in categories:
                bucket = buckets.setdefault(category, {m: [[] for _ in FIELDS] for m in METHODS})
                for method,residual in zip(METHODS,residuals):
                    for samples,v in zip(bucket[method],residual):
                        samples.append((day,v))
    require(len(covered) == 15658 and covered == list(range(45700,61358)), "paired coverage")
    require(skipped == [61358,61359], "unexpected exclusions")
    counts = {key: len(value["linear"][0]) for key,value in buckets.items()}
    require(sum(counts[k] for k in ("1984-1993","1994-2020","2021-2024","2025-2026")) == len(covered),
            "period strata must partition paired sample")
    require(counts["leap_stencil"]+counts["nonleap_stencil"] == len(covered), "leap partition")
    summaries = {key: {method: {field: {"unit":unit, **summarize(pairs)}
                               for field,unit,pairs in zip(FIELDS,UNITS,series)}
                       for method,series in data.items()} for key,data in buckets.items()}
    formal = {hour: {field: {"unit":unit, "median":statistics.median(values),
                             "zero_count":sum(v == 0 for v in values), "count":len(values)}
                     for field,unit,values in zip(FIELDS,UNITS,series)}
              for hour,series in errors.items()}
    report = {"schema": "astra-c04-interpolation-study-v1", "source": meta,
              "reference": "same combined regularized C04 solution at 12h UTC",
              "physical_residual_uncertainty": None,
              "quantiles": "type-7 linear, absolute residual",
              "signed_residual": "interpolated minus reference",
              "coverage": {"paired_days":len(covered), "first_mjd":covered[0],
                           "last_mjd":covered[-1], "excluded_noon_mjd":skipped, "strata":counts},
              "statistics": summaries, "formal_error_summary": formal}
    (dest/"report.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(f"C04 paired interpolation: {len(covered)} noon epochs; {len(skipped)} excluded; "
          f"{len(FIELDS)*len(METHODS)*len(covered)} residuals; leap days {counts['leap_day']}; "
          f"leap stencils {counts['leap_stencil']}")
    for field in FIELDS:
        for method in METHODS:
            v=summaries["all"][method][field]
            print(f"C04 {field} {method}: RMS {v['rms']:.9g} {v['unit']}, "
                  f"p95 {v['p95_abs']:.9g}, max {v['max_abs']:.9g}")
    print("C04 source integrity, paired coverage and empirical statistics PASS; no physical bound")


def self_test():
    xs=[-86400,0,86401,172801]
    target=43200
    weights=lagrange_weights(xs,target)
    require(abs(sum(weights)-1)<1e-14, "constant reproduction")
    for power in (1,2,3):
        value=math.fsum(w*(x/86400)**power for w,x in zip(weights,xs))
        require(abs(value-(target/86400)**power)<1e-13, "polynomial reproduction")
    day=57753
    require(coordinates(day,(day-1,day,day+1,day+2)) == xs, "2016 leap stencil")
    values={}
    for d in (day-1,day,day+1,day+2):
        v=[0.0]*8
        v[2]=tai_offset(d)-36.4
        values[d]=(tuple(v),tuple([0.0]*8))
    for nodes in ((day,day+1),(day-1,day,day+1,day+2)):
        require(abs(interpolate(day,nodes,values)[2]-(tai_offset(day)-36.4))<1e-12,
                "UT1-TAI continuity")
    for xs,target in (([0,0],0),([0,1],2)):
        try:
            lagrange_weights(xs,target)
        except ValueError:
            pass
        else:
            raise ValueError("invalid interpolation accepted")
    require(percentile([0.,10.],.95)==9.5, "quantile example")
    print("C04 polynomial, leap, refusal and quantile self-tests PASS")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    require(__debug__, "scientific assertions must not be disabled")
    self_test()
    meta,sources=verify_archive()
    daily=parse(sources["c04-0h.txt"],0,meta["files"]["c04-0h.txt"])
    noon=parse(sources["c04-12h.txt"],12,meta["files"]["c04-12h.txt"])
    study(daily,noon,args.output,meta)


if __name__ == "__main__":
    main()
