"""Evaluate the frozen DE441 Horizons corpus with JS and both Rust kernels.

No network reference acquisition, tolerance tuning, or production switch.
DE440/DE441 model-family screening and CSPICE/ERFA same-kernel numerical
checks are gates. DE442/DE441 and JS comparisons remain diagnostics; retain
all failures, including the historical Uranus/Neptune cross-model failures.
"""
import csv
import hashlib
import io
import json
import math
import pathlib
import statistics
import subprocess
import sys
import zipfile
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from importlib.metadata import version

import erfa
import numpy as np
import spiceypy as spice

ROOT = pathlib.Path(__file__).resolve().parents[1]
J2000 = datetime(2000, 1, 1, 12)
JD = 2451545.0
C = 299792.458
AU = 149597870.7
SOLAR_RADIUS_KM = 695700.0  # IAU 2015 B3; fixed before the experiment
ZIP_SHA = "90d484ef097d79d2a2516728cd53132372f94845ecd0d293f1d887343b975c17"
KERNEL_SHA = {
    "DE440s": "c1c7feeab882263fc493a9d5a5b2ddd71b54826cdf65d8d17a76126b260a49f2",
    "DE442s": "54d97562a5b094d298b1b8eafa5a2e17e3e010ce85e1a366d07f003ad159323c",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def signed(a, b):
    return (a - b + 180) % 360 - 180


def tt_seconds(label):
    delta = datetime.fromisoformat(label) - J2000
    return Decimal(delta.days * 86400 + delta.seconds) + Decimal(delta.microseconds) / 1000000


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def ecliptic(tt, v):
    day = tt / 86400
    x, y, z = erfa.pnm06a(JD, day) @ v
    eps = erfa.obl06(JD, day) + erfa.nut06a(JD, day)[1]
    yy, zz = math.cos(eps)*y + math.sin(eps)*z, -math.sin(eps)*y + math.cos(eps)*z
    return math.degrees(math.atan2(yy, x)) % 360, math.degrees(math.atan2(zz, math.hypot(x, yy)))


def oracle(tt, et, target):
    # Separate CSPICE/ERFA implementation. Keep the prior all-ray result
    # for ablation and the finite-ray occultation convention for the gate.
    expected_et = tt + erfa.dtdb(JD, tt / 86400, 0.0, 0.0, 0.0, 0.0)
    obs, _ = spice.spkez(399, et, "J2000", "NONE", 0)
    sun, _ = spice.spkez(10, et, "J2000", "NONE", 0)
    r, delay = spice.spkez(target, et, "J2000", "CN", 399)
    earth_from_sun = obs[:3] - sun[:3]
    em = np.linalg.norm(earth_from_sun) / AU
    e = earth_from_sun / np.linalg.norm(earth_from_sun)
    p = r[:3] / np.linalg.norm(r[:3])
    unbent = p.copy()
    # Independent geometric test: use the retarded solar center as seen
    # from the observer, with an opaque nominal photosphere. The forward
    # finite ray must intersect the Sun *before* reaching the target.
    solar_ray, _ = spice.spkez(10, et, "J2000", "CN", 399)
    projection = float(np.dot(solar_ray[:3], unbent))
    impact = float(np.linalg.norm(np.cross(solar_ray[:3], unbent)))
    target_range = float(np.linalg.norm(r[:3]))
    occulted = target != 10 and 0.0 < projection < target_range and impact <= SOLAR_RADIUS_KM
    if target != 10:
        body, _ = spice.spkez(target, et-delay, "J2000", "NONE", 0)
        sun_emission, _ = spice.spkez(10, et-delay, "J2000", "NONE", 0)
        q = body[:3] - sun_emission[:3]
        q /= np.linalg.norm(q)
        p = erfa.ld(1.0, p, q, e, em, 1e-6 / max(em, 1.0)**2)
    v = obs[3:] / C
    proper = erfa.ab(p, v, em, math.sqrt(1.0 - float(v @ v)))
    lon, lat = ecliptic(tt, proper)
    trial = unbent if occulted else p
    trial_lon, trial_lat = ecliptic(tt, erfa.ab(trial, v, em, math.sqrt(1.0 - float(v @ v))))
    return expected_et, lon, lat, delay, (occulted, impact, projection, target_range, trial_lon, trial_lat)


def stats(values, rows, limit):
    # Keep signed error and worst input, while scoring absolute errors.
    # Each entry is (row_index, signed residual).
    if not values:
        raise ValueError("empty group")
    ordered = sorted(values, key=lambda x: abs(x[1]))
    index, worst = ordered[-1]
    absolute = [abs(x[1]) for x in ordered]
    row = rows[index]
    return {"count": len(values), "missing": 0, "median": statistics.median(absolute),
            "p95": absolute[math.ceil(0.95 * len(absolute))-1],
            "max": abs(worst), "signed_worst": worst, "worst_epoch_tt": row["epoch_tt"],
            "worst_target": int(row["target"]), "worst_strata": row["strata"],
            "limit": limit, "exceeds": None if limit is None else sum(bool(x > limit) for x in absolute)}


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: compare-jpl-position-matrix.py DE440s.bsp DE442s.bsp OUTPUT")
    kernels = dict(zip(KERNEL_SHA, map(pathlib.Path, sys.argv[1:3]), strict=True))
    out = pathlib.Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    for dependency, expected in {"pyerfa": "2.0.1.5", "numpy": "2.2.6", "spiceypy": "6.0.3"}.items():
        if version(dependency) != expected:
            raise ValueError(f"unmatched dependency: {dependency}")
    archive = ROOT / "tests/fixtures/jpl-position-reference-v1.zip"
    manifest_bytes = (ROOT / "tests/fixtures/jpl-position-matrix-v1.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    if sha(archive.read_bytes()) != ZIP_SHA:
        raise ValueError("archive identity mismatch")
    with zipfile.ZipFile(archive) as z:
        source_bytes, positions_bytes = z.read("source.json"), z.read("positions.csv")
        source, freeze = json.loads(source_bytes), json.loads(z.read("freeze.json"))
    if not (sha(source_bytes) == freeze["source_sha256"]
            and sha(positions_bytes) == freeze["positions_sha256"]
            and sha(manifest_bytes) == freeze["manifest_sha256"] == source["manifest_sha256"]
            and source["positions_sha256"] == freeze["positions_sha256"]
            and not source["coverage_failures"] and source["model"] == "DE441"
            and source["observer"] == 399 and freeze["run_id"] == "49776928823"):
        raise ValueError("reference provenance mismatch")
    rows = list(csv.DictReader(io.StringIO(positions_bytes.decode("utf-8"))))
    targets = {t["target"]: t for t in manifest["targets"]}
    expected = {(t, e) for t in targets for e in manifest["epochs_tt"]}
    keys = {(int(r["target"]), r["epoch_tt"]) for r in rows}
    if not (len(rows) == len(keys) == freeze["total_pairs"] == 34139
            and expected <= keys and len(expected) == 30070):
        raise ValueError("reference coverage mismatch")
    tt = [tt_seconds(r["epoch_tt"]) for r in rows]
    # The requested JD is rounded for transport; use the original TT label.
    # 0.01 s is the existing preregistered source epoch validation limit.
    for row, t in zip(rows, tt, strict=True):
        if abs((Decimal(row["returned_jd_tt"]) - Decimal(2451545))*86400 - t) > Decimal("0.01"):
            raise ValueError("reference time mismatch")
    input_path = out / "input-tt.csv"
    input_path.write_text("".join(f"{r['target']},{t}\n" for r, t in zip(rows, tt, strict=True)), encoding="utf-8")
    outputs = {}
    js_out = out / "JS.csv"
    with js_out.open("w", encoding="utf-8") as f:
        subprocess.run(["node", str(ROOT / "scripts/probe-jpl-position-matrix.mjs"), str(input_path)], cwd=ROOT, stdout=f, check=True)
    outputs["JS"] = js_out
    for name, kernel in kernels.items():
        if sha(kernel.read_bytes()) != KERNEL_SHA[name]:
            raise ValueError(f"wrong kernel digest: {name}")
        path = out / (name + ".csv")
        with path.open("w", encoding="utf-8") as f:
            subprocess.run([str(ROOT / "rust/target/release/examples/jpl_position_matrix_probe"), str(kernel), str(input_path)], stdout=f, check=True)
        outputs[name] = path

    summary = {"reference": freeze, "kernels": KERNEL_SHA, "models": {}, "gates": {},
               "historical_cross_model_failures_retained": [7, 8],
               "js_convention": "Legacy GeoVector/Ecliptic, EclipticGeoMoon for Moon; body-center and correction differences are not isolated; diagnostic only."}
    for model, path in outputs.items():
        groups = defaultdict(list)
        same = defaultdict(list)
        trial_groups = defaultdict(list)
        occulted_rows = []
        external_limits = {}
        numerical_limits = {"lon_arcsec": 0.0001, "lat_arcsec": 0.0001, "tdb_seconds": 2e-6, "delay_seconds": 2e-6}
        candidate = list(csv.reader(path.open(newline="", encoding="utf-8")))
        if len(candidate) != len(rows):
            raise ValueError(f"missing candidate rows: {model}")
        if model != "JS":
            spice.furnsh(str(kernels[model]))
        try:
            with (out / (model + "-residuals.csv")).open("w", newline="", encoding="utf-8") as stream, (out / (model + "-occultation-diagnostic.csv")).open("w", newline="", encoding="utf-8") as diagnostic:
                diagnostic_writer = csv.writer(diagnostic)
                diagnostic_writer.writerow(["index", "target", "epoch_tt", "occulted", "impact_km", "projection_km", "range_km", "old_lon_arcsec", "old_lat_arcsec", "trial_lon_arcsec", "trial_lat_arcsec"])
                writer = csv.writer(stream)
                writer.writerow(["index", "target", "epoch_tt", "strata", "reference_lon_deg", "reference_lat_deg",
                                 "candidate_lon_deg", "candidate_lat_deg", "lon_arcsec", "lat_arcsec",
                                 "same_kernel_lon_arcsec", "same_kernel_lat_arcsec", "same_kernel_tdb_seconds", "same_kernel_delay_seconds"])
                for index, (r, c, t) in enumerate(zip(rows, candidate, tt, strict=True)):
                    target = int(r["target"])
                    if int(c[0]) != index or int(c[1]) != target or abs(float(c[2])-float(t)) > 2e-6:
                        raise ValueError(f"candidate key/TT mismatch: {model} {index}")
                    if model == "JS" and len(c) == 5:
                        lon, lat = map(float, c[3:5])
                        numerical = {}
                    elif model != "JS" and len(c) == 8:
                        et, lon, lat, delay = map(float, c[3:7])
                        oet, olon, olat, odelay, geometry = oracle(float(t), et, target)
                        occulted, _, _, _, trial_lon, trial_lat = geometry
                        if c[7] not in ("true", "false") or (c[7] == "true") != occulted:
                            raise ValueError(f"Rust/CSPICE occultation classification mismatch: {model} {index}")
                        numerical = {"lon_arcsec": signed(lon, trial_lon)*3600, "lat_arcsec": (lat-trial_lat)*3600,
                                     "tdb_seconds": et-oet, "delay_seconds": delay-odelay}
                    else:
                        raise ValueError("invalid candidate shape")
                    if not (math.isfinite(lon) and math.isfinite(lat) and 0 <= lon <= 360 and -90 <= lat <= 90
                            and all(map(math.isfinite, numerical.values()))):
                        raise ValueError("invalid candidate coordinates")
                    ref_lon, ref_lat = float(r["matched45_lon_deg"]), float(r["matched45_lat_deg"])
                    residuals = {"lon_arcsec": signed(lon, ref_lon)*3600, "lat_arcsec": (lat-ref_lat)*3600}
                    if model != "JS":
                        occulted, impact, projection, target_range, trial_lon, trial_lat = geometry
                        trial_errors = (signed(trial_lon, ref_lon)*3600, (trial_lat-ref_lat)*3600)
                        old_errors = (signed(olon, ref_lon)*3600, (olat-ref_lat)*3600)
                        diagnostic_writer.writerow([index, target, r["epoch_tt"], occulted, impact, projection, target_range, *old_errors, *trial_errors])
                        trial_groups[target, "lon_arcsec"].append((index, trial_errors[0]))
                        trial_groups[target, "lat_arcsec"].append((index, trial_errors[1]))
                        if occulted:
                            occulted_rows.append({"target": target, "epoch_tt": r["epoch_tt"], "impact_km": impact, "old_lon_arcsec": old_errors[0], "old_lat_arcsec": old_errors[1], "trial_lon_arcsec": trial_errors[0], "trial_lat_arcsec": trial_errors[1]})
                    if model == "JS":
                        external_limits[target, "lon_arcsec"] = targets[target]["js_legacy_lon_screen_arcsec"]
                        external_limits[target, "lat_arcsec"] = None
                    else:
                        external_limits[target, "lon_arcsec"] = targets[target]["matched_model_lon_max_arcsec"]
                        external_limits[target, "lat_arcsec"] = targets[target]["matched_model_lat_max_arcsec"]
                    for strata in ["all", *sorted(set(r["strata"].split(";")) - {""})]:
                        for coordinate, error in residuals.items():
                            groups[target, strata, coordinate].append((index, error))
                        for coordinate, error in numerical.items():
                            same[target, strata, coordinate].append((index, error))
                    writer.writerow([index, target, r["epoch_tt"], r["strata"], ref_lon, ref_lat, lon, lat,
                                     *residuals.values(), *(numerical.get(k, "") for k in numerical_limits)])
        finally:
            if model != "JS":
                spice.kclear()
        external = [{"target": t, "stratum": s, "coordinate": c, **stats(v, rows, external_limits[t, c])}
                    for (t, s, c), v in sorted(groups.items())]
        internal = [{"target": t, "stratum": s, "coordinate": c, **stats(v, rows, numerical_limits[c])}
                    for (t, s, c), v in sorted(same.items())]
        failed_external = [x for x in external if x["stratum"] == "all" and x["exceeds"]]
        failed_internal = [x for x in internal if x["stratum"] == "all" and x["exceeds"]]
        summary["models"][model] = {"external_comparison": external, "same_kernel": internal,
                                    "external_screen_failed": failed_external, "same_kernel_failed": failed_internal,
                                    "external_status": "FAIL" if failed_external else "PASS",
                                    "external_role": "DE440/DE441 family control" if model == "DE440s" else "diagnostic only"}
        if model != "JS":
            trial = [{"target": t, "coordinate": c, **stats(v, rows, external_limits[t, c])} for (t,c), v in sorted(trial_groups.items())]
            failed = [x for x in trial if x["exceeds"]]
            summary["models"][model]["occultation_hypothesis"] = {"solar_radius_km": SOLAR_RADIUS_KM, "occulted": occulted_rows, "all_target_stats": trial, "failed": failed, "role": "Independent old/new convention ablation; corrected Rust checked against trial on every row"}
            print("Occultation hypothesis", model, json.dumps({"occulted": occulted_rows, "failed": failed}, allow_nan=False), flush=True)
        summary["gates"][model + "_external"] = ("FAIL" if failed_external else "PASS") if model == "DE440s" else "DIAGNOSTIC"
        if model != "JS":
            summary["gates"][model + "_same_kernel"] = "FAIL" if failed_internal else "PASS"
        for target in targets:
            metrics = {x["coordinate"]: x for x in external if x["stratum"] == "all" and x["target"] == target}
            print(model, target, json.dumps(metrics, allow_nan=False), flush=True)
    write_json(out / "summary.json", summary)
    print("Gates:", json.dumps(summary["gates"]), flush=True)
    if "FAIL" in summary["gates"].values():
        raise SystemExit("Predeclared comparison gate failed; all completed residuals retained")


if __name__ == "__main__":
    main()
