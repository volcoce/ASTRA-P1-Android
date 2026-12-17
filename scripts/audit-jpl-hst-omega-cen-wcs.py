"""Preregistered, training-only audit of the frozen Omega Cen prior WCS."""
import csv
import hashlib
import importlib.util
import io
import json
import pathlib
import re
import sys
import tempfile
import urllib.request
import zipfile

import numpy as np
from scipy.ndimage import map_coordinates
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.time import Time
from astropy.wcs import WCS
from stwcs.wcsutil import HSTWCS
import astropy.units as u

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = ROOT / "tests/fixtures/jpl-hst-omega-cen-wcs-audit-v1.json"
CFG = json.loads(P.read_text())
TOL = CFG["numerical_tolerances"]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


v = load("v1", "register-jpl-hst-fixed-control.py")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


def sky(x):
    x = np.asarray(x, dtype=float)
    return SkyCoord(x[:, 0]*u.deg, x[:, 1]*u.deg, frame="icrs")


def sep(a, b):
    return sky(a).separation(sky(b)).arcsec


def grid(nx, ny):
    return np.array([(x, y) for y in np.linspace(.2*(ny-1), .8*(ny-1), 3)
                     for x in np.linspace(.2*(nx-1), .8*(nx-1), 3)])


def perimeter(nx, ny):
    x = np.linspace(-.5, nx-.5, 65)
    y = np.linspace(-.5, ny-.5, 65)
    return np.vstack((np.column_stack((x, np.full_like(x, -.5))),
                      np.column_stack((np.full_like(y, nx-.5), y)),
                      np.column_stack((x[::-1], np.full_like(x, ny-.5))),
                      np.column_stack((np.full_like(y, -.5), y[::-1]))))


def sample(data, xy, crpix, crval, cdelt):
    q = (xy-crval)/cdelt+crpix-1.
    inside = ((q >= 0) & (q <= np.array(data.shape[::-1])-1)).all(axis=1)
    result = np.full(len(q), np.nan)
    if inside.any():
        result[inside] = map_coordinates(np.asarray(data, float), q[inside, ::-1].T,
                                         order=1, mode="constant", cval=np.nan, prefilter=False)
    return result, inside


def maxabs(x):
    return float(np.max(np.abs(x))) if len(x) else None


def refaxes(path, chip):
    with fits.open(path, memmap=False) as h:
        result = []
        for name in ("DX", "DY"):
            found = [x for x in h if x.name == name and int(x.header.get("CCDCHIP", -1)) == chip]
            if len(found) > 1:
                raise ValueError("ambiguous CRDS axis")
            if not found:
                result.append(None)
                continue
            x = found[0]
            vals = lambda k, d: np.array([float(x.header.get(f"{k}{i}", d)) for i in (1, 2)])
            result.append((np.asarray(x.data).copy(), vals("CRPIX", 0), vals("CRVAL", 0), vals("CDELT", 1)))
        return result


def lookup(w, header, chip, points, refs):
    ltv = np.array([header.get("LTV1", 0), header.get("LTV2", 0)], float)
    ltm = np.array([[header.get("LTM1_1", 1), header.get("LTM1_2", 0)],
                    [header.get("LTM2_1", 0), header.get("LTM2_2", 1)]], float)
    if not np.array_equal(ltm, np.eye(2)):
        return {"status": "UNSUPPORTED_NON_UNIT_LTM", "ltm": ltm.tolist()}
    physical = points + 1 - ltv
    raw_d = np.zeros_like(physical)
    support_d = np.ones(len(points), bool)
    axes = []
    corrected = w.deepcopy()
    first = np.array([[header["OCX11"], header["OCX10"]],
                      [header["OCY11"], header["OCY10"]]], dtype=np.float32)
    scale = float(header["IDCSCALE"])
    for kind, key, names in (("D2IM", "D2IMFILE", ("det2im1", "det2im2")),
                              ("NPOL", "NPOLFILE", ("cpdis1", "cpdis2"))):
        ref = refaxes(refs[key], chip) if key in refs else [None, None]
        if kind == "NPOL" and all(x is not None for x in ref):
            norm = (np.linalg.inv(first/scale) @ np.array([x[0].ravel() for x in ref])).astype(np.float32)
            expected = norm.reshape(2, *ref[0][0].shape)
        else:
            expected = [x[0] if x is not None else None for x in ref]
        for j, name in enumerate(names):
            old = getattr(w, name)
            new = getattr(corrected, name)
            r = ref[j]
            a = {"kind": kind, "axis": j+1, "raw_present": r is not None, "embedded_present": old is not None}
            if r is None or old is None:
                a["status"] = "BOTH_ABSENT" if r is None and old is None else "PRESENCE_MISMATCH"
            else:
                data, crpix, crval, cdelt = r
                origin = crval+ltv
                a.update(array_equal=bool(np.array_equal(old.data, expected[j])),
                         raw_crpix=crpix.tolist(), embedded_crpix=old.crpix.tolist(),
                         raw_cdelt=cdelt.tolist(), embedded_cdelt=old.cdelt.tolist(),
                         raw_crval=crval.tolist(), embedded_crval=old.crval.tolist(),
                         physical_crval=origin.tolist(),
                         origin_delta_px=(old.crval-origin).tolist(),
                         grid_equal=bool(np.array_equal(old.crpix, crpix) and np.array_equal(old.cdelt, cdelt)))
                new.crval = tuple(origin)
                a["status"] = "AUDITED"
                if kind == "D2IM":
                    values, inside = sample(data, physical, crpix, crval, cdelt)
                    raw_d[:, j] = values
                    support_d &= inside
            axes.append(a)
    report = {"axes": axes, "ltv": ltv.tolist(), "ltm": ltm.tolist()}
    if all(a["status"] == "BOTH_ABSENT" or
           (a["status"] == "AUDITED" and a["array_equal"] and a["grid_equal"]) for a in axes):
        xy = points[support_d]+1
        if len(xy):
            before = w.det2im(xy, 1)-xy
            after = corrected.det2im(xy, 1)-xy
            report.update(d2im_supported_points=len(xy),
                          d2im_archived_max_component_px=maxabs(before-raw_d[support_d]),
                          d2im_physical_max_component_px=maxabs(after-raw_d[support_d]))
        if "NPOLFILE" in refs and len(xy):
            nref = refaxes(refs["NPOLFILE"], chip)
            if all(x is not None for x in nref):
                raw_n, masks = [], []
                for data, crpix, crval, cdelt in nref:
                    val, ok = sample(data, physical[support_d]+raw_d[support_d], crpix, crval, cdelt)
                    raw_n.append(val)
                    masks.append(ok)
                ok = masks[0] & masks[1]
                target = np.column_stack(raw_n)[ok]*scale
                def npol(ww):
                    clean = ww.deepcopy()
                    clean.cpdis1 = clean.cpdis2 = None
                    return (ww.pix2foc(xy[ok], 1)-clean.pix2foc(xy[ok], 1)) @ first.T
                if ok.any():
                    report.update(npol_supported_points=int(ok.sum()),
                                  npol_archived_max_component_arcsec=maxabs(npol(w)-target),
                                  npol_physical_max_component_arcsec=maxabs(npol(corrected)-target))
    report["physical_origin_sky_delta_max_arcsec"] = float(max(sep(
        w.all_pix2world(points, 0), corrected.all_pix2world(points, 0))))
    report["status"] = "LOOKUP_DIAGNOSTIC"
    return report


def fetch_refs(header, out, ledger):
    paths = {}
    for key in ("IDCTAB", "D2IMFILE", "NPOLFILE"):
        name = str(header.get(key, "")).split("$")[-1].strip()
        if name.upper() in ("", "N/A", "NONE"):
            continue
        if not re.fullmatch(r"[a-zA-Z0-9_]+\.fits", name):
            raise ValueError("unexpected calibration name: "+name)
        path = out/name
        url = "https://hst-crds.stsci.edu/unchecked_get/references/hst/"+name
        if not path.exists():
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ASTRA-research/1.0"}), timeout=120) as r:
                raw = r.read(200_000_001)
            if not raw or len(raw)>200_000_000:
                raise ValueError("invalid calibration response")
            path.write_bytes(raw)
        raw = path.read_bytes()
        with fits.open(io.BytesIO(raw)) as h:
            h.verify("exception")
        ledger[name] = {"url": url, "sha256": sha(raw), "bytes": len(raw)}
        paths[key] = path
    return paths


def idc_audit(path, chip, header):
    with fits.open(path, memmap=False) as h:
        order = int(h[0].header["NORDER"])
        rows = [r for r in h[1].data if int(r["DETCHIP"]) == chip and
                str(r["FILTER"]).strip().upper() == "F606W" and
                str(r["DIRECTION"]).strip().lower() in ("forward", "1")]
        if len(rows) != 1:
            return {"status": "NO_UNIQUE_IDC_ROW"}
        r = rows[0]
        names = {"IDCXREF": "XREF", "IDCYREF": "YREF", "IDCV2REF": "V2REF",
                 "IDCV3REF": "V3REF", "IDCTHETA": "THETA", "IDCSCALE": "SCALE",
                 "OCX10": "CX10", "OCX11": "CX11", "OCY10": "CY10", "OCY11": "CY11"}
        return {"status": "EXACT_CHIP_FILTER_ROW", "order": order,
                "reference": {k: float(r[k]) for k in names.values()},
                "header_minus_table": {k: float(header[k])-float(r[j]) for k,j in names.items() if k in header},
                "parity_keyword": h[0].header.get("PARITY")}


def count_inside(w, xy, nx, ny):
    if not len(xy):
        return 0
    p = w.all_world2pix(np.asarray(xy), 0, tolerance=1e-6, maxiter=50, quiet=True)
    mask = np.isfinite(p).all(axis=1) & (p[:, 0] >= -.5) & (p[:, 0] < nx-.5) & (p[:, 1] >= -.5) & (p[:, 1] < ny-.5)
    if mask.any():
        # Require a genuine inverse; do not count divergent solutions.
        check = sep(w.all_pix2world(p[mask], 0), np.asarray(xy)[mask])
        return int(np.sum(check <= 1e-4))
    return 0


def geometry(h, ext, cone, raw, quality, refs):
    c = h["SCI", ext]
    header = c.header
    chip = int(header["CCDCHIP"])
    ny, nx = c.data.shape
    w = WCS(header, fobj=h)
    sw = HSTWCS(h, ext=("SCI", ext))
    points = grid(nx, ny)
    world = w.all_pix2world(points, 0)
    alternate = sw.all_pix2world(points, 0)
    p = w.all_world2pix(world, 0, tolerance=1e-8, maxiter=100)
    center_pix = np.array([(nx-1)/2, (ny-1)/2])
    center, east, north = w.all_pix2world(np.array([center_pix, center_pix+[1,0], center_pix+[0,1]]), 0)
    tang = v.sky_xy([east[0], north[0]], [east[1], north[1]], center).T
    pa = sky([center, center]).position_angle(sky([east, north])).deg
    edges = w.all_pix2world(perimeter(nx, ny), 0)
    distances = sep(edges, np.broadcast_to(cone[:2], edges.shape))
    ld = lookup(w, header, chip, points, refs)
    return {"extver": ext, "ccdchip": chip, "shape_yx": [ny,nx],
            "wcsname": header.get("WCSNAME"), "crpix": w.wcs.crpix.tolist(),
            "crval": w.wcs.crval.tolist(), "cd_deg_per_px": w.pixel_scale_matrix.tolist(),
            "cd_det": float(np.linalg.det(w.pixel_scale_matrix)),
            "local_jacobian_east_north_arcsec_per_px": tang.tolist(),
            "local_det": float(np.linalg.det(tang)), "axis_pa_deg": pa.tolist(),
            "axis_scale_arcsec_per_px": np.linalg.norm(tang, axis=0).tolist(),
            "center_radec": center.tolist(), "footprint_radec": edges.tolist(),
            "max_cone_distance_arcsec": float(distances.max()), "cone_radius_arcsec": cone[2]*3600,
            "sampled_perimeter_inside_cone": bool(np.all(distances<=cone[2]*3600)),
            "raw_training_inside": count_inside(w, raw, nx, ny),
            "quality_training_inside": count_inside(w, quality, nx, ny),
            "astropy_stwcs_max_arcsec": float(max(sep(world, alternate))),
            "roundtrip_max_px": maxabs(p-points),
            "idc": idc_audit(refs["IDCTAB"], chip, header) if "IDCTAB" in refs else {"status":"NO_IDCTAB"},
            "lookup": ld}


def selftest():
    data = np.array([[0.,1.],[2.,3.]])
    z, ok = sample(data, np.array([[1.5,1.5],[0.,1.]]), np.ones(2), np.ones(2), np.ones(2))
    assert np.array_equal(ok,[True,False]) and z[0] == 1.5 and np.isnan(z[1])
    assert len(perimeter(4096,2051)) == 260
    assert abs(sep([[359.999,0]], [[.001,0]])[0]-7.2)<1e-7
    print("Synthetic interpolation, footprint and RA-wrap tests PASS", flush=True)


def main(source, gaia, out):
    out.mkdir(parents=True, exist_ok=True)
    (out/"references").mkdir(exist_ok=True)
    selraw = (source/"selection.json").read_bytes()
    sel = json.loads(selraw)
    inv = json.loads((source/"inventory.json").read_bytes())
    if sel["manifest_sha256"] != sha(v.MANIFEST.read_bytes()) or inv["selection_sha256"] != sha(selraw):
        raise ValueError("selection mismatch")
    if sha(gaia.read_bytes()) != CFG["scope"]["gaia_archive_sha256"]:
        raise ValueError("Gaia archive mismatch")
    roots = CFG["scope"]["roots"]
    if [r["root"] for r in sel["selected"] if r["role"]=="calibration"] != roots:
        raise ValueError("scope mismatch")
    ledger = {p["filename"]: p for p in inv["products"]}
    report = {"status":"DIAGNOSTIC_ONLY","protocol_sha256":sha(P.read_bytes()),
              "selection_sha256":sha(selraw),"gaia_archive_sha256":sha(gaia.read_bytes()),
              "references":{},"results":[],"planet_admission":0,"instrument_covariance":None}
    with zipfile.ZipFile(gaia) as z:
        if z.testzip():
            raise ValueError("Gaia ZIP CRC")
        for root in roots:
            item = {"root":root,"chips":[]}
            try:
                raw = z.read(root+"-gaia.csv")
                req = json.loads(z.read(root+"-gaia.request.json"))
                if sha(raw)!=req["response_sha256"]:
                    raise ValueError("Gaia member mismatch")
                m = re.search(r"CIRCLE\('ICRS',([-.\d]+),([-.\d]+),([-.\d]+)\)",req["adql"])
                if not m:
                    raise ValueError("no original cone")
                cone = list(map(float,m.groups()))
                # Split before parsing any coordinates; no holdout positions, no matches read.
                rows = [r for r in csv.DictReader(io.StringIO(raw.decode())) if v.split(r["source_id"])=="train"]
                item.update(gaia_response_sha256=sha(raw),gaia_cone=cone,raw_training_count=len(rows))
                rawxy = np.array([[float(r["ra"]),float(r["dec"])] for r in rows])
                for name in (root+"_flc.fits",root[:-1]+"j_jif.fits",root+"_spt.fits"):
                    b = (source/"fits"/name).read_bytes()
                    if ledger[name]["status"]!="retrieved" or sha(b)!=ledger[name]["sha256"]:
                        raise ValueError("FITS member mismatch "+name)
                with fits.open(source/"fits"/(root[:-1]+"j_jif.fits")) as h:
                    g=h[0].header
                    guides=[v.fgs.unit(float(g[k+"_RA"]),float(g[k+"_DEC"])) for k in ("GSD","GSR") if str(g.get(k+"_ID","")).strip()]
                with fits.open(source/"fits"/(root+"_spt.fits")) as h:
                    item["spt_metadata"]={k:h[0].header[k] for k in ("RA_TARG","DEC_TARG","RA_V1","DEC_V1","PA_V3","RA_APER","DEC_APER") if k in h[0].header}
                with tempfile.TemporaryDirectory() as tmp:
                    prior, prov = v.prepare_prior(source/"fits"/(root+"_flc.fits"),pathlib.Path(tmp)/(root+"_flc.fits"))
                    item["prior"]=prov
                    if prior is None:
                        raise ValueError("no a priori headerlet")
                    with fits.open(prior,memmap=False) as h:
                        ph=h[0].header
                        mid=(ph["EXPSTART"]+ph["EXPEND"])/2
                        year=Time(mid,format="mjd",scale="utc").tdb.jyear
                        cat,excluded=v.catalogue(rows,year,guides)
                        quality=np.asarray([s[1] for s in cat]).reshape(-1,2)
                        item.update(quality_training_count=len(cat),guide_training_excluded_count=len(excluded),
                                    pointing_metadata={k:ph[k] for k in ("RA_TARG","DEC_TARG","PA_V3","POSTARG1","POSTARG2","APERTURE","IDCTAB","D2IMFILE","NPOLFILE") if k in ph})
                        refs=fetch_refs(ph,out/"references",report["references"])
                        for c in h:
                            if c.name=="SCI" and c.data is not None:
                                item["chips"].append(geometry(h,int(c.header["EXTVER"]),cone,rawxy,quality,refs))
                chips=item["chips"]
                if len(chips)==2:
                    item["chip_center_separation_arcsec"]=float(sep([chips[0]["center_radec"]],[chips[1]["center_radec"]])[0])
                item["status"]="AUDITED"
            except Exception as e:
                item.update(status="ERROR",error=str(e))
            report["results"].append(item)
            write(out/"report.json",report)
            print(json.dumps({**item,"chips":[{k:v for k,v in c.items() if k!="footprint_radec"} for c in item["chips"]]}),flush=True)
    if any(r["status"]!="AUDITED" for r in report["results"]):
        raise SystemExit("incomplete audit; evidence retained")


if __name__=="__main__":
    selftest()
    if sys.argv[1:]!=["--self-test"]:
        if len(sys.argv)!=4:
            raise SystemExit("usage: SCRIPT SOURCE GAIA_ZIP OUTPUT")
        main(*map(pathlib.Path,sys.argv[1:]))
