"""Audit archived WFC3 subarray lookup origins against exact CRDS references.

Keep archived bytes immutable; correct CRVAL on a copied Astropy WCS only.
This is a numerical lookup equivalence test, not absolute FGS calibration.
"""
import hashlib
import importlib.util
import io
import json
import pathlib
import sys
import zipfile

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS

ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("geometry",ROOT/"scripts/map-jpl-hst-pixel-v2v3.py")
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
GEOMETRY_SHA="081ce8e6570a0d50b70945cf875cbb584908f30fb0452ff1157417f1c7e5dd2f"
# Numerical reproduction tolerances only; not scientific accuracy gates.
PIXEL_TOL=1e-10
IDEAL_TOL=1e-9


def reference_axes(path,chip):
    with fits.open(path,memmap=False) as h:
        result=[]
        for axis in ("DX","DY"):
            found=[x for x in h if x.name==axis and int(x.header.get("CCDCHIP",-1))==chip]
            if len(found)!=1:raise ValueError("ambiguous reference axis")
            x=found[0]
            result.append((x.data.copy(),np.array([float(x.header.get(f"CRVAL{i}",0)) for i in (1,2)]),
                           np.array([float(x.header.get(f"CRPIX{i}",0)) for i in (1,2)]),
                           np.array([float(x.header.get(f"CDELT{i}",1)) for i in (1,2)])))
    return result


def nrm(a):return float(np.max(np.abs(a)))


def audit(h,record,refs):
    sci=h["SCI",1];header=sci.header
    chip=int(header["CCDCHIP"])
    ltv=np.array([float(header[k]) for k in ("LTV1","LTV2")])
    ltm=np.array([[float(header.get("LTM1_1",1)),float(header.get("LTM1_2",0))],
                  [float(header.get("LTM2_1",0)),float(header.get("LTM2_2",1))]])
    if not np.array_equal(ltm,np.eye(2)):raise ValueError("not an unbinned subarray")
    dref=reference_axes(refs["D2IMFILE"],chip);nref=reference_axes(refs["NPOLFILE"],chip)
    first=np.array([[header["OCX11"],header["OCX10"]],[header["OCY11"],header["OCY10"]]],dtype=np.float32)
    scale=float(header["IDCSCALE"])
    expected_n=(np.linalg.inv(first/scale)@np.array([x[0].ravel() for x in nref])).astype(np.float32).reshape(2,*nref[0][0].shape)
    archived=WCS(header,fobj=h)
    corrected=archived.deepcopy()
    audit_axes=[]
    for kind,ref,expected,names in (
        ("D2IM",dref,[x[0] for x in dref],("det2im1","det2im2")),
        ("NPOL",nref,expected_n,("cpdis1","cpdis2"))):
        for i,name in enumerate(names):
            old=getattr(archived,name);new=getattr(corrected,name)
            if old is None or new is None:raise ValueError("missing embedded lookup")
            data,crval,crpix,cdelt=ref[i]
            if not np.array_equal(old.data,expected[i]):raise ValueError("lookup array differs from CRDS/normalization")
            if not np.array_equal(old.crpix,crpix) or not np.array_equal(old.cdelt,cdelt):raise ValueError("lookup grid scale/reference pixel mismatch")
            expected_origin=crval+ltv
            # Test the observed sign discrepancy, not an arbitrary fitted offset.
            if not np.array_equal(old.crval,crval-ltv):raise ValueError("archive origin is not the observed STWCS sign convention")
            new.crval=tuple(expected_origin)
            audit_axes.append({"kind":kind,"axis":i+1,"data_equal":True,
                "archived_crval":old.crval.tolist(),"corrected_crval":expected_origin.tolist()})
    xy=np.array([x["pixel_zero_based"] for x in record["chips"][0]["points"]])+1.
    det=xy-ltv
    raw_d,_=g.lookup(refs["D2IMFILE"],chip,det)
    raw_n,_=g.lookup(refs["NPOLFILE"],chip,det+raw_d)
    def sample(w):
        d=w.det2im(xy,1)-xy
        no_n=w.deepcopy();no_n.cpdis1=None;no_n.cpdis2=None
        n=(w.pix2foc(xy,1)-no_n.pix2foc(xy,1))@first.T
        return d,n
    before_d,before_n=sample(archived);after_d,after_n=sample(corrected)
    dmax=nrm(after_d-raw_d);nmax=nrm(after_n-scale*raw_n)
    if dmax>PIXEL_TOL or nmax>IDEAL_TOL:raise ValueError("corrected lookup numerical equivalence failed")
    return {"image":record["image"],"chip":chip,"ltv":ltv.tolist(),"axes":audit_axes,"points":len(xy),
            "archived_d2im_max_abs_component_pixel":nrm(before_d-raw_d),
            "archived_npol_max_abs_component_arcsec":nrm(before_n-scale*raw_n),
            "corrected_d2im_max_abs_component_pixel":dmax,"corrected_npol_max_abs_component_arcsec":nmax}


def main():
    pilot,geometry,out=map(pathlib.Path,sys.argv[1:])
    out.mkdir(parents=True,exist_ok=True)
    if g.sha(pilot.read_bytes())!=g.PILOT_SHA or g.sha(geometry.read_bytes())!=GEOMETRY_SHA:
        raise ValueError("wrong archive identity")
    results=[]
    with zipfile.ZipFile(pilot) as p,zipfile.ZipFile(geometry) as z:
        if p.testzip() or z.testzip():raise ValueError("CRC failure")
        report=json.loads(z.read("report.json"))
        for name,meta in report["references"].items():
            data=z.read("references/"+name)
            if g.sha(data)!=meta["sha256"]:raise ValueError("reference hash mismatch")
            (out/name).write_bytes(data)
        for record in report["results"]:
            raw=p.read(record["image"])
            if g.sha(raw)!=record["sha256"]:raise ValueError("source hash mismatch")
            refs={k:out/v for k,v in record["reference_files"].items()}
            with fits.open(io.BytesIO(raw),memmap=False) as h:results.append(audit(h,record,refs))
        if len(results)!=7 or sum(r["points"] for r in results)!=63:raise ValueError("incomplete audit")
    summary={"status":"LOOKUP_EQUIVALENCE_ONLY","results":results,
             "pixel_to_body_calibration_verified":False,"instrument_covariance":None}
    (out/"report.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    print(json.dumps(results),flush=True)


if __name__=="__main__":main()
