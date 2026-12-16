"""Acquire the preregistered independent TT position matrix (issue #52).

Research-only, no ASTRA engine import or evaluation. Run with the pinned
research venv: python scripts/acquire-jpl-position-matrix.py EVIDENCE_DIR
Network requests are serial, cached by request, and never used by app tests.
"""
import csv
import hashlib
import json
import math
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from importlib.metadata import version

import erfa
import numpy as np

MANIFEST = pathlib.Path(__file__).resolve().parents[1] / "tests/fixtures/jpl-position-matrix-v1.json"
DAY = timedelta(days=1)
HOUR = timedelta(hours=1)
J2000 = datetime(2000, 1, 1, 12)


def iso(t):
    return t.isoformat(timespec="milliseconds")


def jd(t):
    delta = t - J2000
    seconds = Decimal(delta.days * 86400 + delta.seconds) + Decimal(delta.microseconds) / 1000000
    return Decimal(2451545) + seconds / 86400


def signed(a, b):
    return (a - b + 180) % 360 - 180


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def transform(t, ra, dec):
    a, d = math.radians(ra), math.radians(dec)
    v = np.array([math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d)])
    day = float(jd(t) - Decimal(2451545))
    x, y, z = erfa.pnm06a(2451545., day) @ v
    eps = erfa.obl06(2451545., day) + erfa.nut06a(2451545., day)[1]
    yy, zz = math.cos(eps)*y + math.sin(eps)*z, -math.sin(eps)*y + math.cos(eps)*z
    return math.degrees(math.atan2(yy, x)) % 360, math.degrees(math.atan2(zz, math.hypot(x, yy)))


class Acquisition:
    def __init__(self, manifest, output):
        self.m = manifest
        self.output = output
        self.raw = output / "raw"
        self.raw.mkdir(parents=True, exist_ok=True)
        self.rows = {}
        self.tags = defaultdict(set)
        self.requests = {}
        self.last_request = None

    def request(self, target, epochs):
        cfg = self.m["source"]
        jds = [f"{jd(t):.10f}" for t in epochs]
        params = dict(cfg["params"], format="text", COMMAND=f"'{target}'",
                      TLIST=",".join("'" + j + "'" for j in jds))
        for key in ("CENTER", "QUANTITIES"):
            params[key] = "'" + params[key] + "'"
        url = cfg["endpoint"] + "?" + urllib.parse.urlencode(params)
        # Canonical GET URL identifies the scientific request independent of transport.
        # JPL's documented file API avoids URL length limits on long TLIST batches.
        endpoint = "https://ssd.jpl.nasa.gov/api/horizons_file.api"
        input_text = "!$$SOF\n" + "\n".join(
            f"{k}={v}" for k, v in params.items() if k != "format") + "\n!$$EOF\n"
        boundary = "astra-horizons-" + sha(input_text.encode())[:32]
        post_body = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"format\"\r\n\r\ntext\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"input\"; filename=\"horizons.txt\"\r\n"
            f"Content-Type: text/plain\r\n\r\n{input_text}\r\n--{boundary}--\r\n"
        ).encode("ascii")
        transport = {"method": "POST", "endpoint": endpoint, "input_text": input_text,
                     "content_type": f"multipart/form-data; boundary={boundary}",
                     "body_sha256": sha(post_body), "api_version": "1.0"}
        request = urllib.request.Request(endpoint, data=post_body,
                                         headers={"Content-Type": transport["content_type"]},
                                         method="POST")
        key = sha(url.encode())
        raw_path, meta_path = self.raw / (key + ".txt"), self.raw / (key + ".json")
        if raw_path.exists():
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
            raw = raw_path.read_bytes()
            if metadata["url"] != url or metadata["sha256"] != sha(raw) or metadata.get("transport") != transport:
                raise ValueError("cached request provenance mismatch")
        else:
            if self.last_request is not None:
                time.sleep(max(0, cfg["serial_min_delay_seconds"] - (time.monotonic() - self.last_request)))
            metadata = {"url": url, "params": params, "transport": transport, "requested_utc": datetime.now(timezone.utc).isoformat()}
            write_json(meta_path, metadata)
            metadata["attempts"] = []
            for attempt in range(5):
                try:
                    with urllib.request.urlopen(request, timeout=90) as response:
                        raw = response.read(2_000_001)
                        metadata["http_date"] = response.headers.get("Date")
                    self.last_request = time.monotonic()
                    break
                except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as error:
                    self.last_request = time.monotonic()
                    code = getattr(error, "code", None)
                    metadata["attempts"].append({"utc": datetime.now(timezone.utc).isoformat(),
                                                 "http_status": code, "error": str(error)})
                    write_json(meta_path, metadata)
                    if code not in (None, 429, 500, 502, 503, 504) or attempt == 4:
                        raise
                    retry_after = getattr(error, "headers", {}).get("Retry-After") if getattr(error, "headers", None) else None
                    delay = max(5 * 2**attempt, int(retry_after) if retry_after and retry_after.isdigit() else 0)
                    print(f"Transient Horizons error {code}: target {target}, retry {attempt+1}, delay {delay}s", flush=True)
                    time.sleep(delay)
            if len(raw) > 2_000_000:
                raise ValueError("unexpected response size")
            raw_path.write_bytes(raw)
            metadata["sha256"] = sha(raw)
            metadata["retrieved_utc"] = datetime.now(timezone.utc).isoformat()
            write_json(meta_path, metadata)
        body = raw.decode("utf-8")
        if not re.search(r"^API VERSION:\s*1\.0\s*$", body, re.M):
            raise ValueError(f"unrecognized Horizons file API version: {key}")
        for name, ident in (("Target", target), ("Center", self.m["observer"])):
            line = re.search(rf"^{name} body name:.*\({ident}\).*?$", body, re.M)
            if not line or not re.search(r"\b" + cfg["expected_model"] + r"\b", line.group()):
                raise ValueError(f"unmatched source model or {name} ID: {target}, {key}")
        if not all(token in body for token in ("ObsEcLon", "ObsEcLat", "ICRF", "$$SOE", "$$EOE")):
            raise ValueError(f"missing expected columns: {key}")
        table = body.split("$$SOE", 1)[1].split("$$EOE", 1)[0].strip()
        parsed = list(csv.reader(table.splitlines()))
        if len(parsed) != len(epochs):
            raise ValueError(f"wrong row count: {key}; expected {len(epochs)}, got {len(parsed)}")
        for t, requested, record in zip(epochs, jds, parsed, strict=True):
            fields = [x.strip() for x in record if x.strip()]
            actual = Decimal(fields[0])
            if abs(actual - Decimal(requested)) * 86400 > Decimal(str(cfg["epoch_return_max_error_seconds"])):
                raise ValueError(f"returned epoch mismatch: {key}")
            raw_angles = list(map(Decimal, fields[-4:]))
            if any(not x.is_finite() for x in raw_angles):
                raise ValueError("nonfinite reference angles")
            if any(x.as_tuple().exponent > -cfg["min_ra_dec_decimal_places"] for x in raw_angles[-2:]):
                raise ValueError("insufficient ICRF angle resolution")
            lon31, lat31, ra, dec = map(float, raw_angles)
            if not (0 <= lon31 <= 360 and -90 <= lat31 <= 90 and 0 <= ra <= 360 and -90 <= dec <= 90):
                raise ValueError("invalid reference angles")
            lon, lat = transform(t, ra, dec)
            if (target, t) in self.rows:
                raise ValueError("duplicate reference row")
            self.rows[target, t] = (requested, fields[0], *fields[-4:], lon, lat, key)
        self.requests[key] = metadata["sha256"]
        print(f"Verified reference batch: target {target}, {len(epochs)} epochs; total {len(self.rows)}", flush=True)

    def add(self, target, epochs, tag):
        dates = sorted(set(epochs))
        for t in dates:
            self.tags[target, t].add(tag)
        missing = [t for t in dates if (target, t) not in self.rows]
        # POST run 49776006835 returned exactly the first 80 of 100 JDs.
        # Keep the preregistered scientific matrix intact; cap only transport
        # chunks below the observed truncation boundary.
        size = min(self.m["source"]["batch_size"], 50)
        for i in range(0, len(missing), size):
            self.request(target, missing[i:i+size])

    def longitude(self, target, t):
        return self.rows[target, t][6]

    def direction(self, target, t):
        row = self.rows[target, t]
        a, d = map(math.radians, map(float, row[4:6]))
        return np.array([math.cos(d)*math.cos(a), math.cos(d)*math.sin(a), math.sin(d)])

    def mark(self, target, dates, reason):
        for t in dates:
            self.tags[target, t].add(reason)

    def candidates(self, target, dates):
        wraps, stations = [], []
        for a, b in zip(dates, dates[1:]):
            x, y = self.longitude(target, a), self.longitude(target, b)
            if abs(y - x) > 180 and abs(signed(y, x)) < 180:
                wraps.append((a, b))
        for a, b, c in zip(dates, dates[1:], dates[2:]):
            x = signed(self.longitude(target, b), self.longitude(target, a))
            y = signed(self.longitude(target, c), self.longitude(target, b))
            if x * y <= 0 and (x != 0 or y != 0):
                stations.append((a, b, c))
        return wraps, stations


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    if version("pyerfa") != "2.0.1.5" or version("numpy") != "2.2.6":
        raise ValueError("use pinned research dependency versions")
    raw_manifest = MANIFEST.read_bytes()
    m = json.loads(raw_manifest)
    output = pathlib.Path(sys.argv[1])
    output.mkdir(parents=True, exist_ok=True)
    acq = Acquisition(m, output)
    epochs = [datetime.fromisoformat(x) for x in m["epochs_tt"]]
    targets = [x["target"] for x in m["targets"]]
    lo, hi = map(datetime.fromisoformat, m["range_inclusive"])
    if epochs != sorted(set(epochs)) or len(epochs) != m["unique_base_epochs"] or len(epochs)*len(targets) != m["base_target_epoch_pairs"] or epochs[0] != lo or epochs[-1] != hi:
        raise ValueError("invalid preregistered base matrix")
    for target in targets:
        acq.add(target, epochs, "base")
    quarterly = [datetime(y, month, 1, 12) for y in range(lo.year, hi.year+1) for month in (1, 4, 7, 10)]
    coverage = {}
    for target in targets:
        wrap_count = station_count = rapid_count = 0

        def refine(groups, kind):
            for group in groups:
                acq.mark(target, group, kind)
            if groups:
                g = groups[0]
                midpoint = g[1] if len(g) == 3 else g[0] + (g[1] - g[0])/2
                acq.add(target, [midpoint + n*HOUR for n in range(-24, 25) if lo <= midpoint+n*HOUR <= hi], kind + "_hourly")

        for year in m["daily_scan_years"]:
            daily = [t for t in epochs if t.year == year and t.hour == 12 and t.minute == t.second == t.microsecond == 0]
            wraps, stations = acq.candidates(target, daily)
            refine(wraps, "wrap")
            refine(stations, "station")
            wrap_count += len(wraps)
            station_count += len(stations)
            if target == 301:
                for a, b in zip(daily, daily[1:]):
                    if abs(signed(acq.longitude(target, b), acq.longitude(target, a))) >= 14:
                        acq.mark(target, (a, b), "rapid_moon")
                        rapid_count += 1
            if target != 10:
                closest = min(daily, key=lambda t: math.atan2(np.linalg.norm(np.cross(acq.direction(10, t), acq.direction(target, t))), np.dot(acq.direction(10, t), acq.direction(target, t))))
                acq.mark(target, (closest,), "minimum_solar_separation")
        if target != 10 and not wrap_count:
            wraps, _ = acq.candidates(target, quarterly)
            if wraps:
                a, b = wraps[0]
                days = [a + n*DAY for n in range((b-a).days+1)]
                acq.add(target, days, "supplemental_wrap_search")
                refined, _ = acq.candidates(target, days)
                refine(refined, "wrap")
                wrap_count += len(refined)
        coverage[str(target)] = {"wrap_candidates": wrap_count, "station_candidates": station_count, "rapid_moon_pairs": rapid_count}
    failures = [str(t) for t in targets if not coverage[str(t)]["wrap_candidates"] or (t not in (10, 301) and not coverage[str(t)]["station_candidates"]) or (t == 301 and not coverage[str(t)]["rapid_moon_pairs"])]
    with (output / "positions.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["target", "epoch_tt", "requested_jd_tt", "returned_jd_tt", "lon31_deg", "lat31_deg", "ra45_deg", "dec45_deg", "matched45_lon_deg", "matched45_lat_deg", "request_sha256", "strata"])
        for (target, t), row in sorted(acq.rows.items()):
            writer.writerow([target, iso(t), *row, ";".join(sorted(acq.tags[target, t]))])
    report = {"manifest_sha256": sha(raw_manifest), "script_sha256": sha(pathlib.Path(__file__).read_bytes()), "positions_sha256": sha((output / "positions.csv").read_bytes()), "model": m["source"]["expected_model"], "observer": m["observer"], "pyerfa": version("pyerfa"), "numpy": version("numpy"), "base_pairs": m["base_target_epoch_pairs"], "total_pairs": len(acq.rows), "raw_sha256_by_request": acq.requests, "coverage": coverage, "coverage_failures": failures}
    write_json(output / "source.json", report)
    if failures:
        raise ValueError("incomplete preregistered case coverage: " + ", ".join(failures))
    print("Independent reference acquired; no ASTRA comparison performed:", len(acq.rows))


if __name__ == "__main__":
    main()
