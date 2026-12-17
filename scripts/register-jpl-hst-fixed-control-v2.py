"""Preregistered Omega Cen v2: fixed empirical PSF and training-only pattern search."""
import csv
import importlib.util
import io
import json
import pathlib
import sys
import tempfile
import zipfile

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = ROOT / "tests/fixtures/jpl-hst-fixed-control-v2.json"
CFG = json.loads(P.read_text())
RADIUS = CFG["pattern"]["final_match_radius_arcsec"]


def load_v1():
    spec = importlib.util.spec_from_file_location(
        "v1", ROOT / "scripts/register-jpl-hst-fixed-control.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def reciprocal(x, y):
    if not len(x) or not len(y):
        return np.empty((0, 2), dtype=int), np.empty(0)
    d, j = cKDTree(y).query(x)
    _, i = cKDTree(x).query(y)
    k = np.flatnonzero((d <= RADIUS) & (i[j] == np.arange(len(x))))
    return np.column_stack((k, j[k])), d[k]


def design(x):
    return np.column_stack((np.ones(len(x)), x))


def pattern(x, y, image_order, gaia_order):
    """Only training catalogue coordinates may reach this function."""
    if len(x) < 10 or len(y) < 10:
        return None, {"status": "INSUFFICIENT_TRAINING_INPUT"}
    best = None
    tied = False
    hypotheses = 0
    p = CFG["pattern"]
    for angle in p["rotations_deg"]:
        a = np.deg2rad(angle)
        rot = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
        xr = x @ rot
        delta = (y[gaia_order[:p["gaia_brightest"]]][None, :, :]
                 - xr[image_order[:p["image_brightest"]]][:, None, :]).reshape(-1, 2)
        for phase in p["bin_phases"]:
            q = np.floor(delta / p["translation_bin_arcsec"] + phase).astype(np.int64)
            bins, counts = np.unique(q, axis=0, return_counts=True)
            order = np.lexsort((bins[:, 1], bins[:, 0], -counts))
            for k in order[:p["hypothesis_bins_per_rotation_phase"]]:
                shift = (bins[k] + .5 - phase) * p["translation_bin_arcsec"]
                pairs, d = reciprocal(xr + shift, y)
                hypotheses += 1
                score = (len(pairs), -float(d @ d))
                signature = tuple(map(tuple, pairs.tolist()))
                if best is None or score[0] > best[0][0] or (
                        score[0] == best[0][0] and score[1] > best[0][1] + 1e-12):
                    best = (score, signature, pairs, angle, shift)
                    tied = False
                elif score[0] == best[0][0] and abs(score[1] - best[0][1]) <= 1e-12:
                    tied |= signature != best[1]
    if best is None:
        return None, {"status": "NO_PATTERN", "hypotheses": hypotheses}
    score, _, pairs, angle, shift = best
    meta = {"hypotheses": hypotheses, "pattern_training_matches": score[0],
            "pattern_training_sse_arcsec2": -score[1], "seed_rotation_deg": angle,
            "seed_shift_arcsec": shift.tolist()}
    if tied or len(pairs) < CFG["split"]["min_training_matches"]:
        return None, {**meta, "status": "AMBIGUOUS_PATTERN" if tied else "INSUFFICIENT_TRAINING_MATCHES"}
    A, target = design(x[pairs[:, 0]]), y[pairs[:, 1]]
    if np.linalg.matrix_rank(A) != 3:
        return None, {**meta, "status": "DEGENERATE_TRAINING"}
    affine = np.linalg.lstsq(A, target, rcond=None)[0]
    residual = A @ affine - target
    meta.update(affine=affine.tolist(), training_max_arcsec=float(np.max(np.linalg.norm(residual, axis=1))))
    if meta["training_max_arcsec"] > RADIUS:
        return None, {**meta, "status": "TRAINING_RESIDUAL_GATE_FAILED"}
    return (affine, pairs), {**meta, "status": "TRAINING_FROZEN"}


def score_holdout(x, y, z, solution):
    """No model updates. z is holdout, y is the training catalogue."""
    affine, pairs = solution
    transformed = design(x) @ affine
    used = pairs[:, 0]
    if len(z):
        d, _ = cKDTree(z).query(transformed[used])
        train_dist = np.linalg.norm(transformed[used] - y[pairs[:, 1]], axis=1)
        if np.any((d <= RADIUS) & (d < train_dist)):
            return np.empty((0, 2), int), "AMBIGUOUS_TRAINING_IDENTITY"
    free = np.setdiff1d(np.arange(len(x)), used)
    hold, _ = reciprocal(transformed[free], z)
    hold[:, 0] = free[hold[:, 0]]
    return hold, ("REGISTERED_DIAGNOSTIC" if len(hold) >= CFG["split"]["min_holdout_matches"]
                  else "INSUFFICIENT_HOLDOUT_MATCHES")


def metrics(residual):
    if not len(residual):
        return None
    norm = np.linalg.norm(residual, axis=1)
    return {"count": len(norm), "mean_arcsec": residual.mean(axis=0).tolist(),
            "rms_arcsec": float(np.sqrt(np.mean(norm**2))), "max_arcsec": float(norm.max()),
            "empirical_covariance_arcsec2": np.cov(residual, rowvar=False).tolist() if len(norm) > 1 else None}


def selftest():
    rng = np.random.default_rng(442)
    x = rng.uniform(-60, 60, (48, 2))
    theta = np.deg2rad(.5)
    rot = np.array([[np.cos(theta), np.sin(theta)], [-np.sin(theta), np.cos(theta)]])
    truth = x @ rot + [8.4, -11.2]
    y = truth[:32]
    z = truth[32:]
    # Add training distractors and shuffle catalogue order; image includes held-out stars.
    y = np.concatenate((y, rng.uniform(-120, 120, (25, 2))))
    idx = rng.permutation(len(y))
    y = y[idx]
    s, m = pattern(x, y, np.arange(len(x)), np.arange(len(y)))
    if s is None:
        raise AssertionError(m)
    frozen = s[0].copy()
    pairs, status = score_holdout(x, y, z, s)
    assert status == "REGISTERED_DIAGNOSTIC" and len(pairs) == 16
    assert np.max(np.abs(design(x) @ frozen - truth)) < 1e-9
    assert not set(s[1][:, 0]) & set(pairs[:, 0])
    # Deliberately wrong holdout data cannot affect the training fit.
    score_holdout(x, y, z + 1000, s)
    assert np.array_equal(frozen, s[0])
    assert pattern(x[:5], y, np.arange(5), np.arange(len(y)))[0] is None
    print("Synthetic pattern, split isolation, holdout and insufficient-input tests PASS", flush=True)


def fit_psf(model, image, err, dq, points, header):
    ltm = np.array([[header.get("LTM1_1", 1), header.get("LTM1_2", 0)],
                    [header.get("LTM2_1", 0), header.get("LTM2_2", 1)]], float)
    if not np.array_equal(ltm, np.eye(2)):
        raise ValueError("non-unit LTM not supported")
    offset = np.array([header.get("LTV1", 0), header.get("LTV2", 0)], float)
    # Photutils STDPSF model coordinates are zero-based detector coordinates.
    results, failed = [], []
    for sx, sy, proxy in points:
        ix, iy = int(round(sx)), int(round(sy))
        sl = np.s_[iy-3:iy+4, ix-3:ix+4]
        data, sigma = image[sl], err[sl]
        if (data.shape != (7, 7) or not np.isfinite(data).all()
                or not np.isfinite(sigma).all() or np.any(sigma <= 0) or np.any(dq[sl] != 0)):
            failed.append({"seed": [sx, sy], "reason": "INVALID_STAMP"})
            continue
        yy, xx = np.mgrid[iy-3:iy+4, ix-3:ix+4]
        xx, yy = xx - offset[0], yy - offset[1]
        def residual(p):
            x, y, flux, bg = p
            model.x_0 = x - offset[0]
            model.y_0 = y - offset[1]
            model.flux = flux
            return ((model(xx, yy) + bg - data) / sigma).ravel()
        try:
            fit = least_squares(residual, [sx, sy, max(proxy, 1.), np.median(data)],
                                bounds=([sx-1.5, sy-1.5, 0., -np.inf],
                                        [sx+1.5, sy+1.5, np.inf, np.inf]), max_nfev=100)
            if not fit.success or not np.isfinite(fit.x).all() or fit.x[2] <= 0:
                raise ValueError("nonconverged or invalid PSF fit")
            results.append({"pixel": fit.x[:2].tolist(), "flux": float(fit.x[2]),
                            "seed": [sx, sy], "weighted_sse": float(fit.fun @ fit.fun),
                            "active_bounds": fit.active_mask.tolist()})
        except (ValueError, RuntimeError) as e:
            failed.append({"seed": [sx, sy], "reason": str(e)})
    return results, failed


def reduce(source, gaia, psf, out):
    from astropy.io import fits
    from astropy.time import Time
    from astropy.wcs import WCS
    from photutils.psf import GriddedPSFModel
    v = load_v1()
    selraw = (source / "selection.json").read_bytes()
    sel = json.loads(selraw)
    inv = json.loads((source / "inventory.json").read_bytes())
    if sel["manifest_sha256"] != v.sha(v.MANIFEST.read_bytes()) or inv["selection_sha256"] != v.sha(selraw):
        raise ValueError("wrong v1 selection")
    roots = CFG["scope"]["roots"]
    if [r["root"] for r in sel["selected"] if r["role"] == "calibration"] != roots:
        raise ValueError("calibration scope differs from preregistration")
    files = {r["filename"]: r for r in inv["products"]}
    for p in files.values():
        raw = (source / "fits" / p["filename"]).read_bytes()
        if p["status"] != "retrieved" or v.sha(raw) != p["sha256"]:
            raise ValueError("wrong frozen FITS identity")
    if v.sha(gaia.read_bytes()) != CFG["scope"]["gaia_archive_sha256"]:
        raise ValueError("wrong Gaia archive")
    if v.sha(psf.read_bytes()) != (psf.parent / "psf.sha256").read_text().split()[0]:
        raise ValueError("PSF acquisition digest mismatch")
    models = {c: GriddedPSFModel.read(str(psf), format="stdpsf", detector_id=3-c) for c in (1, 2)}
    report = {"status": "FEASIBILITY_ONLY", "protocol_sha256": v.sha(P.read_bytes()),
              "selection_sha256": v.sha(selraw), "gaia_archive_sha256": v.sha(gaia.read_bytes()),
              "psf_sha256": v.sha(psf.read_bytes()), "primary_planet_groups": {"7": 0, "8": 0},
              "instrument_covariance": None, "results": []}
    with zipfile.ZipFile(gaia) as z:
        if z.testzip():
            raise ValueError("Gaia archive CRC failure")
        for root in roots:
            item = {"root": root}
            try:
                raw = z.read(root + "-gaia.csv")
                request = json.loads(z.read(root + "-gaia.request.json"))
                if v.sha(raw) != request["response_sha256"]:
                    raise ValueError("wrong Gaia response digest")
                rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
                item["gaia_response_sha256"] = v.sha(raw)
                with fits.open(source / "fits" / (root[:-1] + "j_jif.fits")) as h:
                    g = h[0].header
                    guides = [v.fgs.unit(float(g[k+"_RA"]), float(g[k+"_DEC"]))
                              for k in ("GSD", "GSR") if str(g.get(k+"_ID", "")).strip()]
                with tempfile.TemporaryDirectory() as tmp:
                    prior, provenance = v.prepare_prior(source / "fits" / (root+"_flc.fits"),
                                                       pathlib.Path(tmp) / (root+"_flc.fits"))
                    item["wcs_provenance"] = provenance
                    if prior is None:
                        raise ValueError("no independent prior")
                    with fits.open(prior, memmap=False) as h:
                        if h[0].header.get("MTFLAG", False) or h[0].header["FILTER"] != "F606W":
                            raise ValueError("unexpected exposure type")
                        mid = (h[0].header["EXPSTART"] + h[0].header["EXPEND"]) / 2
                        year = Time(mid, format="mjd", scale="utc").tdb.jyear
                        science = [c for c in h if c.name == "SCI" and c.data is not None and c.data.ndim == 2]
                        first = science[0]
                        origin = WCS(first.header, fobj=h).all_pix2world(
                            [[first.data.shape[1]/2, first.data.shape[0]/2]], 0)[0].tolist()
                        detections, coords, failures = [], [], []
                        for c in science:
                            ext, chip = int(c.header["EXTVER"]), int(c.header["CCDCHIP"])
                            image = np.asarray(c.data, float)
                            dq, err = h["DQ", ext].data, np.asarray(h["ERR", ext].data, float)
                            points = v.detect(image, dq)
                            fitted, failed = fit_psf(models[chip], image, err, dq, points, c.header)
                            failures.extend({"chip": ext, **f} for f in failed)
                            if not fitted:
                                continue
                            world = WCS(c.header, fobj=h).all_pix2world([f["pixel"] for f in fitted], 0)
                            xy = v.sky_xy(world[:, 0], world[:, 1], origin)
                            for f, coord in zip(fitted, xy, strict=True):
                                if np.isfinite(coord).all():
                                    detections.append({"chip": ext, "ccdchip": chip, **f})
                                    coords.append(coord.tolist())
                                else:
                                    failures.append({"chip": ext, **f, "reason": "NONFINITE_WCS"})
                x = np.asarray(coords, float).reshape(-1, 2)
                stars, excluded = v.catalogue(rows, year, guides)
                train = [s for s in stars if v.split(s[0]) == "train"]
                hold = [s for s in stars if v.split(s[0]) == "holdout"]
                def project(group):
                    return (v.sky_xy([s[1][0] for s in group], [s[1][1] for s in group], origin)
                            if group else np.empty((0, 2)))
                mag = {r["source_id"]: float(r["phot_g_mean_mag"] or "inf") for r in rows}
                yi = np.array(sorted(range(len(train)), key=lambda j: (
                    mag[train[j][0]] if np.isfinite(mag[train[j][0]]) else np.inf, train[j][0])), dtype=int)
                xi = np.array(sorted(range(len(x)), key=lambda i: (-detections[i]["flux"], i)), dtype=int)
                y = project(train)
                solution, meta = pattern(x, y, xi, yi)
                item.update(meta, detections=len(x), psf_failures=len(failures),
                            guide_sources_excluded=excluded, training_catalogue_count=len(train),
                            holdout_catalogue_count=len(hold), mid_mjd_utc=mid)
                v.write(out/(root+"-detections.json"), {"detections": detections, "seed_xy_arcsec": coords, "failures": failures})
                matches = []
                if solution is not None:
                    affine, tr = solution
                    # Persist the frozen fit before projecting or matching held-out coordinates.
                    v.write(out/(root+"-frozen-training.json"),
                            {"affine": affine.tolist(), "training_pairs": [
                                {"detection_index": int(i), "source_id": train[j][0]} for i, j in tr]})
                    zxy = project(hold)
                    ho, status = score_holdout(x, y, zxy, solution)
                    item["status"] = status
                    for label, pairs, group, targets in (("train", tr, train, y), ("holdout", ho, hold, zxy)):
                        residual = design(x[pairs[:, 0]]) @ affine - targets[pairs[:, 1]]
                        item[label] = metrics(residual)
                        for (i, j), rr in zip(pairs, residual, strict=True):
                            matches.append({**detections[i], "source_id": group[j][0], "split": label,
                                            "seed_xy_arcsec": x[i].tolist(), "gaia_xy_arcsec": targets[j].tolist(),
                                            "residual_arcsec": rr.tolist(),
                                            "gaia_formal_tangent_covariance_mas2": group[j][2]})
                v.write(out/(root+"-matches.json"), matches)
            except Exception as e:
                item.update(status="ERROR", error=str(e))
            report["results"].append(item)
            v.write(out/"report.json", report)
            print(json.dumps(item, allow_nan=False), flush=True)
    if any(r["status"] == "ERROR" for r in report["results"]):
        raise SystemExit("V2 execution errors; retained all available diagnostics")


if __name__ == "__main__":
    selftest()
    if sys.argv[1:] != ["--self-test"]:
        if len(sys.argv) != 5:
            raise SystemExit("usage: SCRIPT SOURCE GAIA_ZIP PSF_FITS OUT")
        source, gaia, psf, out = map(pathlib.Path, sys.argv[1:])
        out.mkdir(parents=True, exist_ok=True)
        reduce(source, gaia, psf, out)
