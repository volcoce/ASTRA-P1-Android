"""Training-only fixed-position forced ePSF diagnostic; no astrometric fit."""
import csv
import importlib.util
import io
import json
import pathlib
import sys
import tempfile
import zipfile
from collections import Counter

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from astropy.io import fits
from astropy.time import Time
from astropy.wcs import WCS
from photutils.psf import GriddedPSFModel

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = ROOT / "tests/fixtures/jpl-hst-omega-cen-detectability-v1.json"
CFG = json.loads(P.read_text())
K = CFG["constants"]
spec = importlib.util.spec_from_file_location("audit", ROOT/"scripts/audit-jpl-hst-omega-cen-wcs.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
v = audit.v
sha, write = audit.sha, audit.write


def number(x):
    try:
        f = float(x)
        return f if np.isfinite(f) else None
    except (ValueError, TypeError):
        return None


def quality_reasons(row, accepted):
    reasons = []
    if number(row.get("astrometric_params_solved")) not in (31,95):
        reasons.append("solution_type")
    ruwe = number(row.get("ruwe"))
    if ruwe is None or ruwe > 1.4:
        reasons.append("ruwe")
    if row.get("duplicated_source","").lower() in ("true","1","t"):
        reasons.append("duplicate")
    if not accepted and not reasons:
        reasons.append("covariance_propagation_guide_or_other")
    return reasons


def inverse(w, coords, nx, ny):
    if not len(coords):
        return np.empty((0,2)), np.empty(0,bool)
    coords = np.asarray(coords, float).reshape(-1,2)
    p = w.all_world2pix(coords,0,tolerance=1e-6,maxiter=50,quiet=True)
    mask = np.isfinite(p).all(axis=1) & (p[:,0]>=-.5)&(p[:,0]<nx-.5)&(p[:,1]>=-.5)&(p[:,1]<ny-.5)
    indices = np.flatnonzero(mask)
    if len(indices):
        check = audit.sep(w.all_pix2world(p[indices],0),coords[indices])
        mask[indices] &= np.isfinite(check)&(check<=1e-4)
    return p, mask


def linear_fit(data, sigma, template, valid):
    n = int(valid.sum())
    if n < K["masked_min_pixels"]:
        return None
    A = np.column_stack((template[valid],np.ones(n)))/sigma[valid,None]
    b = data[valid]/sigma[valid]
    if not np.isfinite(A).all() or np.linalg.matrix_rank(A)!=2:
        return None
    params = np.linalg.lstsq(A,b,rcond=None)[0]
    cov = np.linalg.inv(A.T@A)
    err = np.sqrt(cov[0,0])
    residual = A@params-b
    if not np.isfinite(err) or err<=0:
        return None
    return {"flux":float(params[0]),"background":float(params[1]),"flux_error":float(err),
            "snr":float(params[0]/err),"reduced_chi2":float(residual@residual/(n-2)),"pixels":n}


def photometry(model, im, err, dq, xy, offset):
    x,y = xy
    ix,iy = int(round(x)),int(round(y))
    r = K["stamp_radius_px"]
    if ix-r<0 or iy-r<0 or ix+r>=im.shape[1] or iy+r>=im.shape[0]:
        return {"edge":True,"strict":None,"masked":None}
    sl = np.s_[iy-r:iy+r+1,ix-r:ix+r+1]
    d,e,q = im[sl],err[sl],dq[sl].astype(np.uint32)
    finite = np.isfinite(d)&np.isfinite(e)&(e>0)
    good = finite&(q==0)
    yy,xx=np.mgrid[iy-r:iy+r+1,ix-r:ix+r+1]
    model.x_0=x-offset[0]
    model.y_0=y-offset[1]
    model.flux=1.
    template=np.asarray(model(xx-offset[0],yy-offset[1]),float)
    bits = {str(1<<b):int(np.count_nonzero(q&(1<<b))) for b in range(16)}
    sat = (q & sum(K["saturation_bits"])) != 0
    strict = linear_fit(d,e,template,good) if good.all() else None
    masked = strict if strict is not None else linear_fit(d,e,template,good)
    return {"edge":False,"dq_pixels":int(np.count_nonzero(q)),"dq_bits":bits,
            "saturated_pixels":int(sat.sum()),"center_saturated":bool(sat[r,r]),
            "invalid_pixels":int((~finite).sum()),"strict":strict,"masked":masked}


def image_peaks(im,dq):
    good=np.isfinite(im)&(dq==0)
    if not good.any():
        return np.empty((0,2))
    bg=float(np.median(im[good]))
    sig=max(1e-8,1.4826*float(np.median(abs(im[good]-bg))))
    clean=np.where(good,im-bg,0).astype(np.float32)
    sm=ndi.gaussian_filter(clean,1.)
    # Same anonymous image peak rule as v1, before the final DQ/shape/edge cuts.
    peak=(sm==ndi.maximum_filter(sm,size=7))&(sm>8*sig)&good
    yy,xx=np.where(peak)
    return np.column_stack((xx,yy))


def nearby(tree,xy):
    return None if tree is None else float(tree.query(xy)[0])


def bins(x, edges):
    return "unknown" if x is None else str(int(np.searchsorted(edges,x,side="right")))


def summarize(rows):
    count=Counter()
    for r in rows:
        p=r["photometry"]
        count["sources"]+=1
        count["mag_bin_"+bins(r["g_mag"],K["mag_bins"])]+=1
        count["confusion_bin_"+bins(r["nearest_raw_training_px"],K["confusion_px"])]+=1
        count["peak_within_3px"]+=int(r["peak_count_3px"]>0)
        count["peak_within_7px"]+=int(r["peak_count_7px"]>0)
        d=r["nearest_v1_detection_px"]
        count["v1_detection_near"]+=int(d is not None and d<=K["diagnostic_proximity_px"])
        count["v1_detection_within_3px"]+=int(d is not None and d<=3)
        for why in r["quality_reasons"]:
            count["quality_rejection_"+why]+=1
        if p["edge"]:
            count["edge"]+=1
        else:
            count["dq_any"]+=int(p["dq_pixels"]>0)
            count["saturation_any"]+=int(p["saturated_pixels"]>0)
            count["center_saturation"]+=int(p["center_saturated"])
            count["invalid_any"]+=int(p["invalid_pixels"]>0)
            for bit,n in p["dq_bits"].items():
                count["dq_bit_"+bit]+=int(n>0)
            count["confusion_lt3_and_dq"]+=int(r["nearest_raw_training_px"] is not None and r["nearest_raw_training_px"]<3 and p["dq_pixels"]>0)
        for mode in ("strict","masked"):
            f=p[mode]
            count[mode+"_fit"]+=int(f is not None)
            if f is not None:
                count[mode+"_snr_bin_"+bins(f["snr"],K["snr_bins"])]+=1
                count[mode+"_snr_ge8"]+=int(f["snr"]>=8)
                count[mode+"_snr_ge8_near_v1"]+=int(f["snr"]>=8 and d is not None and d<=K["diagnostic_proximity_px"])
                count[mode+"_snr_ge8_peak3"]+=int(f["snr"]>=8 and r["peak_count_3px"]>0)
                count[mode+"_snr_ge8_confusion_lt3"]+=int(f["snr"]>=8 and r["nearest_raw_training_px"] is not None and r["nearest_raw_training_px"]<3)
                if mode=="masked":
                    count["masked_snr_ge8_with_dq"]+=int(f["snr"]>=8 and p.get("dq_pixels",0)>0)
    return dict(count)


def chip_audit(h,ext,rows,accepted,model):
    c=h["SCI",ext]
    chip=int(c.header["CCDCHIP"])
    im=np.asarray(c.data,float)
    err=np.asarray(h["ERR",ext].data,float)
    dq=h["DQ",ext].data
    ny,nx=im.shape
    w=WCS(c.header,fobj=h)
    if any(float(c.header.get(k,d))!=d for k,d in (("LTM1_1",1),("LTM2_2",1),("LTM1_2",0),("LTM2_1",0))):
        raise ValueError("non-unit LTM")
    offset=np.array([c.header.get("LTV1",0),c.header.get("LTV2",0)],float)
    raw_coords=[[float(r["ra"]),float(r["dec"])] for r in rows]
    raw_p,raw_ok=inverse(w,raw_coords,nx,ny)
    quality_rows=[r for r in rows if r["source_id"] in accepted]
    quality_coords=[accepted[r["source_id"]] for r in quality_rows]
    quality_p,quality_ok=inverse(w,quality_coords,nx,ny)
    raw_indices=np.flatnonzero(raw_ok)
    raw_points=raw_p[raw_indices]
    raw_ids=[rows[i]["source_id"] for i in raw_indices]
    raw_tree=cKDTree(raw_points) if len(raw_points) else None
    peaks=image_peaks(im,dq)
    detected=v.detect(im,dq)
    peak_tree=cKDTree(peaks) if len(peaks) else None
    det_tree=cKDTree(detected[:,:2]) if len(detected) else None
    output={}
    for cohort,rr,pp,ok in (("raw_reference_epoch",rows,raw_p,raw_ok),
                           ("quality_propagated",quality_rows,quality_p,quality_ok)):
        records=[]
        for i in np.flatnonzero(ok):
            row=rr[i]
            id_=row["source_id"]
            xy=pp[i]
            nearest=None
            if raw_tree is not None:
                dd,jj=raw_tree.query(xy,k=min(2,len(raw_points)))
                for d,j in zip(np.atleast_1d(dd),np.atleast_1d(jj)):
                    if raw_ids[j]!=id_:
                        nearest=float(d)
                        break
            record={"source_id":id_,"pixel":xy.tolist(),"g_mag":number(row.get("phot_g_mean_mag")),
                    "quality_admitted":id_ in accepted,"quality_reasons":quality_reasons(row,id_ in accepted),
                    "nearest_raw_training_px":nearest,
                    "nearest_image_peak_px":nearby(peak_tree,xy),
                    "peak_count_3px":len(peak_tree.query_ball_point(xy,3)) if peak_tree else 0,
                    "peak_count_7px":len(peak_tree.query_ball_point(xy,7)) if peak_tree else 0,
                    "nearest_v1_detection_px":nearby(det_tree,xy),
                    "photometry":photometry(model,im,err,dq,xy,offset)}
            records.append(record)
        output[cohort]=records
    return {"extver":ext,"ccdchip":chip,"anonymous_peaks":len(peaks),"v1_detections":len(detected),
            "cohorts":{k:summarize(r) for k,r in output.items()}},output


def selftest():
    yy,xx=np.mgrid[-3:4,-3:4]
    t=np.exp(-(xx**2+yy**2)/2)
    e=np.full_like(t,2.)
    valid=np.ones(t.shape,bool)
    f=linear_fit(123*t+7,e,t,valid)
    assert abs(f["flux"]-123)<1e-10 and abs(f["background"]-7)<1e-10
    valid[3,3]=False
    f=linear_fit(-12*t+7,e,t,valid)
    assert abs(f["flux"]+12)<1e-10 and f["snr"]<0
    valid[:]=False
    assert linear_fit(t,e,t,valid) is None
    assert bins(-1,K["snr_bins"])=="0" and bins(8,K["snr_bins"])=="4"
    assert quality_reasons({"astrometric_params_solved":"3","ruwe":""},False)==["solution_type","ruwe"]
    print("Synthetic signed forced flux, masked fit, bins and quality checks PASS",flush=True)


def main(source,gaia,psf,out):
    out.mkdir(parents=True,exist_ok=True)
    if sha(gaia.read_bytes())!=CFG["scope"]["gaia_archive_sha256"] or sha(psf.read_bytes())!=CFG["scope"]["psf_sha256"]:
        raise ValueError("wrong frozen Gaia or PSF")
    selraw=(source/"selection.json").read_bytes()
    sel=json.loads(selraw)
    inv=json.loads((source/"inventory.json").read_bytes())
    if sel["manifest_sha256"]!=sha(v.MANIFEST.read_bytes()) or inv["selection_sha256"]!=sha(selraw):
        raise ValueError("selection mismatch")
    roots=CFG["scope"]["roots"]
    if [r["root"] for r in sel["selected"] if r["role"]=="calibration"]!=roots:
        raise ValueError("scope mismatch")
    ledger={p["filename"]:p for p in inv["products"]}
    models={chip:GriddedPSFModel.read(str(psf),format="stdpsf",detector_id=3-chip) for chip in (1,2)}
    report={"status":"DIAGNOSTIC_ONLY","protocol_sha256":sha(P.read_bytes()),
            "gaia_archive_sha256":sha(gaia.read_bytes()),"psf_sha256":sha(psf.read_bytes()),
            "selection_sha256":sha(selraw),"results":[],"planet_admission":0,"instrument_covariance":None}
    with zipfile.ZipFile(gaia) as z:
        if z.testzip():
            raise ValueError("Gaia ZIP CRC")
        for root in roots:
            item={"root":root,"chips":[]}
            try:
                raw=z.read(root+"-gaia.csv")
                req=json.loads(z.read(root+"-gaia.request.json"))
                if sha(raw)!=req["response_sha256"]:
                    raise ValueError("Gaia member mismatch")
                # Do not parse numerical coordinates or photometry of reserved catalogue rows.
                rows=[r for r in csv.DictReader(io.StringIO(raw.decode())) if v.split(r["source_id"])=="train"]
                item.update(gaia_response_sha256=sha(raw),raw_training_count=len(rows))
                for name in (root+"_flc.fits",root[:-1]+"j_jif.fits"):
                    b=(source/"fits"/name).read_bytes()
                    if ledger[name]["status"]!="retrieved" or sha(b)!=ledger[name]["sha256"]:
                        raise ValueError("FITS mismatch "+name)
                with fits.open(source/"fits"/(root[:-1]+"j_jif.fits")) as h:
                    g=h[0].header
                    guides=[v.fgs.unit(float(g[k+"_RA"]),float(g[k+"_DEC"])) for k in ("GSD","GSR") if str(g.get(k+"_ID","")).strip()]
                with tempfile.TemporaryDirectory() as tmp:
                    prior,prov=v.prepare_prior(source/"fits"/(root+"_flc.fits"),pathlib.Path(tmp)/(root+"_flc.fits"))
                    item["prior"]=prov
                    if prior is None:
                        raise ValueError("no prior")
                    with fits.open(prior,memmap=False) as h:
                        ph=h[0].header
                        if ph.get("MTFLAG",False) or ph["FILTER"]!="F606W":
                            raise ValueError("unexpected exposure")
                        mid=(ph["EXPSTART"]+ph["EXPEND"])/2
                        year=Time(mid,format="mjd",scale="utc").tdb.jyear
                        cat,excluded=v.catalogue(rows,year,guides)
                        accepted={s[0]:s[1] for s in cat}
                        item.update(quality_training_count=len(accepted),guide_training_excluded_count=len(excluded))
                        for c in h:
                            if c.name=="SCI" and c.data is not None:
                                ext,chip=int(c.header["EXTVER"]),int(c.header["CCDCHIP"])
                                result,details=chip_audit(h,ext,rows,accepted,models[chip])
                                item["chips"].append(result)
                                write(out/f"{root}-sci{ext}-forced.json",details)
                item["status"]="AUDITED"
            except Exception as e:
                item.update(status="ERROR",error=str(e))
            report["results"].append(item)
            write(out/"report.json",report)
            print(json.dumps(item,allow_nan=False),flush=True)
    if any(r["status"]!="AUDITED" for r in report["results"]):
        raise SystemExit("incomplete audit; evidence retained")


if __name__=="__main__":
    selftest()
    if sys.argv[1:]!=["--self-test"]:
        if len(sys.argv)!=5:
            raise SystemExit("usage: SCRIPT SOURCE GAIA_ZIP PSF_FITS OUT")
        main(*map(pathlib.Path,sys.argv[1:]))
