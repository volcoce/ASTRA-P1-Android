"""Compare independently reconstructed image/FGS attitudes in a common frame.

Input is an audited paired-control JSON, NOT the existing WCS-only registration
report. Detector-to-body directions must be obtained from pinned independent
focal-plane calibration (IDCTAB/D2IM/NPOL/SIAF as applicable), not by inverting
the same reconstructed pointing being tested. Missing audit/input is unavailable.
No planetary ephemeris or fit to planetary coordinates.
"""
import hashlib
import json
import pathlib
import sys
from collections import defaultdict

import numpy as np
from scipy.spatial.transform import Rotation

ARCSEC = 206264.80624709636
VARIANTS = ("barycentric", "observer_dependent")
AUDITS = ("pixel_to_body_calibration_verified", "telemetry_frame_and_time_verified",
          "same_observer_and_frame", "guide_crossidentification_verified",
          "image_wcs_prior_independent", "exposure_integration_verified")
ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests/fixtures/jpl-hst-fixed-control-v1.json"


def vectors(x):
    v = np.asarray(x, dtype=float)
    if v.ndim != 2 or v.shape[1] != 3 or not np.isfinite(v).all():
        raise ValueError("invalid direction array")
    if not np.allclose(np.linalg.norm(v, axis=1), 1, atol=1e-10, rtol=0):
        raise ValueError("directions must be unit vectors")
    return v


def matrix(x):
    m = np.asarray(x, dtype=float)
    if m.shape != (3, 3) or not np.isfinite(m).all():
        raise ValueError("invalid attitude matrix")
    if not np.allclose(m.T @ m, np.eye(3), atol=1e-10, rtol=0) or abs(np.linalg.det(m)-1)>1e-10:
        raise ValueError("not a proper rotation")
    return Rotation.from_matrix(m)


def tangent(v):
    a = np.arctan2(v[1], v[0])
    east = np.array([-np.sin(a), np.cos(a), 0.])
    north = np.cross(v, east)
    return east, north


def residual_components(reference, estimate):
    v = reference.apply([1., 0., 0.])
    east, north = tangent(v)
    # Infinitesimal inertial relative rotation: dv = delta cross v.
    # Roll is about V1. Components are local east, north, roll, in arcsec.
    delta = (estimate * reference.inv()).as_rotvec()
    return ARCSEC * np.array([delta @ np.cross(v, east), delta @ np.cross(v, north), delta @ v])


def split(id_):
    return "holdout" if int(hashlib.sha256(id_.encode()).hexdigest(), 16) % 3 == 0 else "train"


def image_attitude(stars, guide_ids):
    ids = [str(s["source_id"]) for s in stars]
    if len(set(ids)) != len(ids) or set(ids) & set(guide_ids):
        raise ValueError("duplicate or shared guide/image source")
    body = vectors([s["body_direction"] for s in stars])
    sky = vectors([s["sky_direction"] for s in stars])
    train = np.array([split(i) == "train" for i in ids])
    if train.sum() < 10 or (~train).sum() < 5:
        raise ValueError("insufficient independent image matches")
    # Require non-collinear directions, not an extrapolation from one star.
    if np.linalg.svd(body[train], compute_uv=False)[1] < 1e-6:
        raise ValueError("degenerate image field")
    rot, _ = Rotation.align_vectors(sky[train], body[train])
    predicted = rot.apply(body)
    residual = []
    for i, (pred, ref) in enumerate(zip(predicted, sky, strict=True)):
        east, north = tangent(ref)
        # Exact tangent-plane residual, signed.
        r = ARCSEC * np.array([pred@east, pred@north]) / (pred@ref)
        residual.append({"source_id":ids[i],"split":split(ids[i]),"arcsec":r.tolist()})
    return rot, residual


def integrate_bins(bins, duration):
    # Input times are verified seconds relative to science exposure start.
    # A missing or overlapping bin is not silently interpolated.
    if not np.isfinite(duration) or duration <= 0 or not bins:
        raise ValueError("missing exposure duration or FGS bins")
    end = 0.
    weights, matrices = [], []
    for b in sorted(bins, key=lambda x:x["start_seconds"]):
        start, stop = float(b["start_seconds"]), float(b["end_seconds"])
        if not np.isfinite([start, stop]).all() or abs(start-end)>1e-6 or stop<=start:
            raise ValueError("FGS time coverage gap/overlap")
        weights.append(stop-start)
        matrices.append(matrix(b["rotation_matrix"]).as_matrix())
        end = stop
    if abs(end-duration)>1e-6:
        raise ValueError("FGS coverage differs from exposure")
    return Rotation.from_matrix(matrices).mean(weights=weights)


def summarize(groups):
    # The visit is the descriptive sampling unit; do not treat bins or stars
    # as independent pointing realizations. A field-wide systematic can
    # correlate visits even when guide IDs differ.
    values = np.asarray([np.mean(v, axis=0) for v in groups.values()], dtype=float)
    if not len(values):
        return {"visits":0,"mean_arcsec":None,"empirical_covariance_arcsec2":None}
    result = {"visits":len(values),"mean_arcsec":values.mean(axis=0).tolist(),
              "rms_arcsec":np.sqrt(np.mean(values**2,axis=0)).tolist(),
              "visit_means_arcsec":dict(zip(groups, values.tolist(), strict=True)),
              "empirical_covariance_arcsec2":None,"full_rank":False}
    # At least four visits are necessary (not sufficient) for a rank-three
    # sample covariance. Never regularize a singular estimate into confidence.
    if len(values)>=4:
        cov = np.cov(values, rowvar=False, ddof=1)
        rank = np.linalg.matrix_rank(values-values.mean(axis=0))
        result.update(sample_rank=int(rank),descriptive_covariance_arcsec2=cov.tolist())
        if rank==3 and np.linalg.eigvalsh(cov).min()>0:
            result.update(full_rank=True,empirical_covariance_arcsec2=cov.tolist())
    return result


def compare(doc, selection):
    records, unavailable = [], []
    groups = {v:{"calibration":defaultdict(list),"holdout":defaultdict(list)} for v in VARIANTS}
    selected={r["root"]:r for r in selection["selected"]}
    if len(selected)!=len(selection["selected"]):raise ValueError("duplicate selected root")
    seen=set()
    for r in doc["exposures"]:
        root=str(r["root"])
        if root in seen: raise ValueError("duplicate exposure")
        seen.add(root)
        if root not in selected:raise ValueError("unregistered exposure")
        try:
            if any(r[k]!=selected[root][k] for k in ("visit","field","role","program")):
                raise ValueError("selection metadata mismatch")
            if r["role"] not in ("calibration","holdout"):raise ValueError("unknown role")
            if not all(r["audits"].get(k) is True for k in AUDITS):raise ValueError("missing calibration/frame/timing audit")
            if not r["provenance"]:raise ValueError("missing provenance")
            guide_ids=[str(i) for i in r["guide_source_ids"]]
            if len(set(guide_ids))!=2:raise ValueError("two distinct guides required")
            if set(r["variants"])!=set(VARIANTS):raise ValueError("both preregistered conventions required")
            first,second=[r["variants"][v] for v in VARIANTS]
            def image_key(v):
                return sorted((str(s["source_id"]),tuple(s["body_direction"])) for s in v["image_stars"])
            def time_key(v):
                return sorted((float(b["start_seconds"]),float(b["end_seconds"])) for b in v["fgs_bins"])
            if image_key(first)!=image_key(second) or time_key(first)!=time_key(second):
                raise ValueError("unpaired detector measurements or FGS bins")
            pair=[]
            for variant in VARIANTS:
                v=r["variants"][variant]
                if v["image_frame"]!=v["fgs_frame"] or not v["image_frame"]:raise ValueError("unmatched frames")
                img, stars=image_attitude(v["image_stars"],guide_ids)
                fgs=integrate_bins(v["fgs_bins"],float(r["duration_seconds"]))
                delta=residual_components(img,fgs)
                held=np.array([x["arcsec"] for x in stars if x["split"]=="holdout"])
                pair.append({"root":root,"visit":r["visit"],"field":r["field"],"role":r["role"],
                    "variant":variant,"guide_source_ids":guide_ids,"difference_east_north_roll_arcsec":delta.tolist(),
                    "image_rotation":img.as_matrix().tolist(),"fgs_rotation":fgs.as_matrix().tolist(),
                    "image_star_residuals":stars,"image_holdout_rms_arcsec":float(np.sqrt(np.mean(np.sum(held**2,axis=1)))),
                    "image_holdout_max_arcsec":float(np.max(np.linalg.norm(held,axis=1)))})
            # Paired completeness: neither convention enters if the other fails.
            for x in pair:
                groups[x["variant"]][r["role"]][r["visit"]].append(x["difference_east_north_roll_arcsec"])
                records.append(x)
        except (ValueError, KeyError, TypeError, np.linalg.LinAlgError) as e:
            unavailable.append({"root":root,"reason":str(e)})
    unavailable.extend({"root":root,"reason":"no audited paired input"} for root in sorted(set(selected)-seen))
    summary={v:{role:summarize(g) for role,g in roles.items()} for v,roles in groups.items()}
    return {"status":"DESCRIPTIVE_ONLY","records":records,"unavailable":unavailable,"summary":summary,
            "instrument_only_covariance":None,"validated_transfer":False,
            "note":"Paired discrepancy covariance includes image measurement/calibration, catalogue and FGS errors and their correlations. It is not an isolated FGS or total instrumental covariance. Holdout field is never used to fit calibration covariance; a single holdout visit cannot validate coverage."}


def selftest():
    rng=np.random.default_rng(442)
    body=np.column_stack((np.ones(100),rng.uniform(-.0004,.0004,(100,2))))
    body/=np.linalg.norm(body,axis=1)[:,None]
    truth=Rotation.from_euler("zyx",[40.,20.,30.],degrees=True)
    stars=[{"source_id":str(i),"body_direction":b.tolist(),"sky_direction":s.tolist()}
           for i,(b,s) in enumerate(zip(body,truth.apply(body),strict=True))]
    img,res=image_attitude(stars,["g1","g2"])
    if (img*truth.inv()).magnitude()*ARCSEC>1e-6:raise ValueError("image attitude regression")
    if max(np.linalg.norm(r["arcsec"]) for r in res)>1e-6:raise ValueError("held-out regression")
    v=truth.apply([1.,0.,0.]);east,north=tangent(v)
    want=np.array([.02,-.03,.04])
    offset=(np.cross(v,east)*want[0]+np.cross(v,north)*want[1]+v*want[2])/ARCSEC
    fgs=Rotation.from_rotvec(offset)*truth
    bins=[{"start_seconds":0.,"end_seconds":3.,"rotation_matrix":fgs.as_matrix().tolist()},
          {"start_seconds":3.,"end_seconds":5.,"rotation_matrix":fgs.as_matrix().tolist()}]
    if not np.allclose(residual_components(truth,integrate_bins(bins,5.)),want,atol=1e-8,rtol=0):raise ValueError("rotation residual regression")
    try:integrate_bins(bins,6.)
    except ValueError:pass
    else:raise ValueError("missing-bin regression")
    g={str(i):[x] for i,x in enumerate([[1,0,0],[0,1,0],[0,0,1],[-1,-1,-1]])}
    if not summarize(g)["full_rank"] or summarize(dict(list(g.items())[:3]))["empirical_covariance_arcsec2"] is not None:raise ValueError("covariance rank regression")
    print("Synthetic image attitude, signed residual, time coverage and covariance tests PASS")


def main():
    selftest()
    if sys.argv[1:]==["--self-test"]:return
    if len(sys.argv)!=4:raise SystemExit("usage: compare-jpl-hst-control-attitudes.py SELECTION.json AUDITED_PAIRS.json REPORT.json")
    raw=pathlib.Path(sys.argv[2]).read_bytes();doc=json.loads(raw)
    selection_raw=pathlib.Path(sys.argv[1]).read_bytes();selection=json.loads(selection_raw)
    manifest=hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    if doc["schema_version"]!=1 or doc["manifest_sha256"]!=manifest or selection["manifest_sha256"]!=manifest:
        raise ValueError("wrong control manifest")
    if doc["selection_sha256"]!=hashlib.sha256(selection_raw).hexdigest():raise ValueError("wrong selection identity")
    report=compare(doc,selection)
    report["input_sha256"]=hashlib.sha256(raw).hexdigest()
    report["selection_sha256"]=doc["selection_sha256"]
    pathlib.Path(sys.argv[3]).write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__=="__main__":main()
