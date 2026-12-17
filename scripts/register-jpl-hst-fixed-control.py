"""Independent pixel-to-Gaia control registration (no FGS attitude fit).

Use archived distortion WCS as seed only. Training stars fit a 6-parameter
tangent-plane correction. Held-out stars never enter this fit. This measures
registration repeatability, not total instrument/FGS covariance.
"""
import csv
import hashlib
import importlib.util
import io
import json
import pathlib
import re
import shutil
import tempfile
import sys
import urllib.parse
import urllib.request

import numpy as np
from astropy.io import fits
from astropy.time import Time
from astropy.wcs import WCS
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from stwcs.wcsutil import headerlet

ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("fgs",ROOT/"scripts/reconstruct-jpl-hst-fgs.py")
fgs=importlib.util.module_from_spec(spec);spec.loader.exec_module(fgs)
MANIFEST=ROOT/"tests/fixtures/jpl-hst-fixed-control-v1.json"


def sha(data):return hashlib.sha256(data).hexdigest()


def write(path,d):path.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n",encoding="utf-8")


def is_prior(name):
    # IDC geometric-distortion solution, optionally with guide-catalogue
    # adjustment. Never use OPUS (uncorrected distortion) or FIT/HSC solutions.
    return re.fullmatch(r"IDC_[A-Z0-9]+(?:-GSC240)?",str(name).upper()) is not None


def prepare_prior(original, destination):
    with fits.open(original,memmap=True) as h:
        active=[str(x.header.get("WCSNAME","")) for x in h if x.name=="SCI"]
        alternatives=[{"index":i,"wcsname":str(x.header.get("WCSNAME","")),
                       "hdrname":str(x.header.get("HDRNAME",""))}
                      for i,x in enumerate(h) if x.name=="HDRLET"]
    record={"active_wcs":active,"headerlets":alternatives}
    if active and all(is_prior(n) for n in active) and len(set(active))==1:
        return original,{**record,"seed_status":"PRIOR_ACTIVE","seed_wcs":active[0]}
    candidates=[x for x in alternatives if is_prior(x["wcsname"]) and x["hdrname"]]
    if not candidates:
        return None,{**record,"seed_status":"NO_INDEPENDENT_DISTORTION_PRIOR"}
    # Prefer the same IDCTAB as the current solution; deterministic GSC240
    # preference and then index. No candidate residuals enter selection.
    current=active[0].split("-")[0].upper() if active else ""
    candidates=[x for x in candidates if x["wcsname"].split("-")[0].upper()==current]
    if not candidates:
        return None,{**record,"seed_status":"NO_MATCHED_IDCTAB_PRIOR"}
    chosen=sorted(candidates,key=lambda x:(not x["wcsname"].upper().endswith("-GSC240"),x["index"]))[0]
    shutil.copyfile(original,destination)
    headerlet.restore_from_headerlet(str(destination),hdrext=chosen["index"],archive=False,force=False)
    with fits.open(destination,memmap=True) as h:
        restored=[str(x.header.get("WCSNAME","")) for x in h if x.name=="SCI"]
    if not restored or any(n!=chosen["wcsname"] or not is_prior(n) for n in restored):
        raise ValueError("headerlet did not restore expected a priori WCS")
    # Verify measured science and data-quality arrays are bitwise unchanged.
    with fits.open(original,memmap=False) as a,fits.open(destination,memmap=False) as b:
        for x in a:
            if x.name in ("SCI","ERR","DQ") and not np.array_equal(x.data,b[x.name,int(x.header["EXTVER"])].data,equal_nan=True):
                raise ValueError("restoring WCS changed measured arrays")
    return destination,{**record,"seed_status":"PRIOR_RESTORED","seed_wcs":chosen["wcsname"],"chosen_headerlet":chosen}


def sky_xy(ra,dec,origin):
    v=np.array([fgs.unit(a,d) for a,d in zip(np.atleast_1d(ra),np.atleast_1d(dec))])
    c=fgs.unit(*origin);b=fgs.basis(*origin)
    return (v@b.T)/(v@c)[:,None]*206264.80624709636


def detect(im,dq):
    good=np.isfinite(im)&(dq==0)
    if not good.any():raise ValueError("no valid image pixels")
    bg=float(np.median(im[good]))
    sig=max(1e-8,1.4826*float(np.median(abs(im[good]-bg))))
    clean=np.where(good,im-bg,0).astype(np.float32)
    sm=ndi.gaussian_filter(clean,1.)
    peak=(sm==ndi.maximum_filter(sm,size=7))&(sm>8*sig)&good
    yy,xx=np.where(peak)
    order=np.argsort(sm[yy,xx],kind="stable")[::-1][:4000]
    points=[]
    for i in order:
        x,y=int(xx[i]),int(yy[i])
        if not (5<=x<im.shape[1]-5 and 5<=y<im.shape[0]-5):continue
        sl=np.s_[y-3:y+4,x-3:x+4]
        if not good[sl].all():continue
        a=clean[sl].astype(float)
        border=np.r_[a[0],a[-1],a[1:-1,0],a[1:-1,-1]]
        a=np.maximum(a-np.median(border),0)
        if a.sum()<=0:continue
        Y,X=np.indices(a.shape);X=X+x-3;Y=Y+y-3
        xc=(a*X).sum()/a.sum();yc=(a*Y).sum()/a.sum()
        dx,dy=X-xc,Y-yc
        cov=np.array([[(a*dx*dx).sum(),(a*dx*dy).sum()],[(a*dx*dy).sum(),(a*dy*dy).sum()]])/a.sum()
        ev=np.linalg.eigvalsh(cov)
        if ev[0]<.35 or ev[1]>5 or ev[1]/ev[0]>3:continue
        points.append([float(xc),float(yc),float(a.sum())])
    return np.array(points,dtype=float).reshape(-1,3)


def query(origin,out):
    fields=["source_id","ref_epoch",*fgs.PARAM,*fgs.ERROR,*[x[2] for x in fgs.CORR],"ruwe","phot_g_mean_mag","astrometric_params_solved","duplicated_source"]
    adql="SELECT "+",".join(fields)+" FROM gaiadr3.gaia_source WHERE 1=CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',%.10f,%.10f,0.07))"%(origin[0],origin[1])
    body=urllib.parse.urlencode({"REQUEST":"doQuery","LANG":"ADQL","FORMAT":"csv","QUERY":adql}).encode()
    with urllib.request.urlopen(urllib.request.Request(fgs.GAIA,data=body,headers={"User-Agent":"ASTRA-research/1.0"}),timeout=120) as r:
        raw=r.read(32*1024*1024+1)
    if len(raw)>32*1024*1024:raise ValueError("catalogue response too large")
    out.write_bytes(raw)
    write(out.with_suffix(".request.json"),{"adql":adql,"url":fgs.GAIA,"request_sha256":sha(body),"response_sha256":sha(raw)})
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8")))
    if not reader.fieldnames or set(fields)-set(reader.fieldnames):raise ValueError("incomplete Gaia response")
    return list(reader)


def catalogue(rows,year,guides):
    admitted=[];excluded=[]
    for row in rows:
        try:
            if int(row["astrometric_params_solved"]) not in (31,95) or not np.isfinite(float(row["ruwe"])) or float(row["ruwe"])>1.4 or row["duplicated_source"].lower() in ("true","1","t"):continue
            cov=fgs.covariance(row)
            v=fgs.catalogue_vector(row,year,np.zeros(5))
            if not np.isfinite(v).all():continue
            # Exclude any plausible guide counterpart rather than use it as
            # an independent image control. Conservative reference/epoch radius.
            ref=fgs.unit(float(row["ra"]),float(row["dec"]))
            if any(min(fgs.separation(v,g),fgs.separation(ref,g))<=2 for g in guides):
                excluded.append(row["source_id"]);continue
            dt=year-float(row["ref_epoch"])
            J=np.array([[1,0,0,dt,0],[0,1,0,0,dt]])
            admitted.append((row["source_id"],fgs.radec(v), (J@cov@J.T).tolist()))
        except (ValueError,TypeError,KeyError):continue
    return admitted,excluded


def split(id_):return "holdout" if int(hashlib.sha256(id_.encode()).hexdigest(),16)%3==0 else "train"


def fit(matches):
    train=[r for r in matches if r["split"]=="train"];hold=[r for r in matches if r["split"]=="holdout"]
    if len(train)<10 or len(hold)<5:return {"status":"INSUFFICIENT_MATCHES","train":len(train),"holdout":len(hold)}
    def design(rows):
        v=np.asarray([r["seed_xy_arcsec"] for r in rows]);return np.column_stack((np.ones(len(v)),v))
    A=design(train);Y=np.array([r["gaia_xy_arcsec"] for r in train])
    if np.linalg.matrix_rank(A)!=3:raise ValueError("degenerate control geometry")
    coef=np.linalg.lstsq(A,Y,rcond=None)[0]
    stats={}
    for label,group in (("train",train),("holdout",hold)):
        res=design(group)@coef-np.array([r["gaia_xy_arcsec"] for r in group])
        for r,v in zip(group,res,strict=True):r["residual_arcsec"]=v.tolist()
        stats[label]={"count":len(group),"mean_arcsec":res.mean(axis=0).tolist(),
                     "rms_arcsec":float(np.sqrt(np.mean(np.sum(res*res,axis=1)))),
                     "max_arcsec":float(np.max(np.linalg.norm(res,axis=1))),
                     "empirical_covariance_arcsec2":np.cov(res,rowvar=False).tolist()}
    return {"status":"REGISTERED_DIAGNOSTIC","affine":coef.tolist(),"statistics":stats,
            "full_instrument_covariance":None}


def selftest():
    rng=np.random.default_rng(442)
    x=rng.uniform(-50,50,(30,2))
    M=np.array([[1.0001,.0002],[-.0003,.9998]])
    y=x@M+[.1,-.2]
    rows=[{"seed_xy_arcsec":a.tolist(),"gaia_xy_arcsec":b.tolist(),"split":"train" if i<20 else "holdout"} for i,(a,b) in enumerate(zip(x,y))]
    r=fit(rows)
    if r["statistics"]["holdout"]["max_arcsec"]>1e-10:raise ValueError("affine regression failed")
    if not is_prior("IDC_2731450pi-GSC240") or is_prior("IDC_2731450pi-FIT_REL_GAIADR3") or is_prior("OPUS"):raise ValueError("prior WCS selection regression")
    print("Synthetic held-out affine and a priori selection tests PASS",flush=True)


def main():
    selftest()
    source=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
    sel=json.loads((source/"selection.json").read_bytes());inv=json.loads((source/"inventory.json").read_bytes())
    if sel["manifest_sha256"]!=sha(MANIFEST.read_bytes()) or inv["selection_sha256"]!=sha((source/"selection.json").read_bytes()):raise ValueError("selection identity mismatch")
    for p in inv["products"]:
        if p["status"]!="retrieved" or sha((source/"fits"/p["filename"]).read_bytes())!=p["sha256"]:raise ValueError("product identity mismatch")
    report=[]
    for r in sel["selected"]:
        root=r["root"];item={"root":root,"role":r["role"],"field":r["field"],"visit":r["visit"],"filter":r["filter"]}
        try:
            with fits.open(source/"fits"/(root[:-1]+"j_jif.fits")) as h:
                g=h[0].header
                guides=[fgs.unit(float(g[k+"_RA"]),float(g[k+"_DEC"])) for k in ("GSD","GSR") if str(g.get(k+"_ID","")).strip()]
                item["guide_ids"]=[str(g.get(k+"_ID","")).strip() for k in ("GSD","GSR")]
                item["guide_flags"]={k:bool(g.get(k,False)) for k in ("T_GSFAIL","T_SGSTAR","T_TLMPRB","T_NOTLM")}
            with tempfile.TemporaryDirectory() as tmp:
                prior,provenance=prepare_prior(source/"fits"/(root+"_flc.fits"),pathlib.Path(tmp)/(root+"_flc.fits"))
                item["wcs_provenance"]=provenance
                if prior is None:
                    item["status"]="NO_INDEPENDENT_WCS_SEED"
                    report.append(item);write(out/"report.json",{"results":report,"status":"FEASIBILITY_ONLY","primary_planet_groups":{"7":0,"8":0}})
                    print(json.dumps(item,allow_nan=False),flush=True)
                    continue
                # Copy selected prior to a scoped in-memory HDUList before
                # deleting the temporary file. No modified FITS in raw archive.
                with fits.open(prior,memmap=False) as original:
                    h=fits.HDUList([x.copy() for x in original])
            with h:
                if h[0].header.get("MTFLAG",False):raise ValueError("moving target in fixed control")
                mid=(float(h[0].header["EXPSTART"])+float(h[0].header["EXPEND"]))/2
                year=Time(mid,format="mjd",scale="utc").tdb.jyear
                science=[x for x in h if x.name=="SCI" and x.data is not None and x.data.ndim==2]
                if not science:raise ValueError("no science image")
                w0=WCS(science[0].header,fobj=h)
                origin=w0.all_pix2world([[science[0].data.shape[1]/2,science[0].data.shape[0]/2]],0)[0].tolist()
                rows=query(origin,out/(root+"-gaia.csv"));stars,excluded=catalogue(rows,year,guides)
                if not stars:raise ValueError("no quality Gaia controls")
                ref=sky_xy([s[1][0] for s in stars],[s[1][1] for s in stars],origin)
                detections=[];seed=[]
                for chip in science:
                    ext=int(chip.header["EXTVER"]);dq=h["DQ",ext].data
                    points=detect(np.asarray(chip.data,dtype=float),dq)
                    if len(points)==0:continue
                    w=WCS(chip.header,fobj=h)
                    world=w.all_pix2world(points[:,:2],0)
                    coords=sky_xy(world[:,0],world[:,1],origin)
                    for a,b in zip(points,coords,strict=True):
                        if not np.isfinite(b).all():continue
                        detections.append({"chip":ext,"pixel":a[:2].tolist(),"flux_proxy":float(a[2])});seed.append(b)
                matches=[]
                if seed:
                    xy=np.asarray(seed)
                    dist,idx=cKDTree(ref).query(xy);_,reverse=cKDTree(xy).query(ref)
                    for i,j in enumerate(idx):
                        if dist[i]>.5 or reverse[j]!=i:continue
                        id_,_,cov=stars[j]
                        matches.append({**detections[i],"source_id":id_,"split":split(id_),"seed_xy_arcsec":xy[i].tolist(),"gaia_xy_arcsec":ref[j].tolist(),"gaia_formal_tangent_covariance_mas2":cov})
                result=fit(matches)
                item.update(mid_mjd_utc=mid,gaia_sources=len(rows),quality_gaia_sources=len(stars),guide_sources_excluded=excluded,
                            detections=len(detections),matches=len(matches),**result)
                write(out/(root+"-matches.json"),matches)
        except Exception as e:item.update(status="ERROR",error=str(e))
        report.append(item);write(out/"report.json",{"results":report,"status":"FEASIBILITY_ONLY","primary_planet_groups":{"7":0,"8":0}})
        print(json.dumps(item,allow_nan=False),flush=True)
    if any(x["status"]=="ERROR" for x in report):raise SystemExit("control reduction incomplete; evidence retained")


if __name__=="__main__":main()
