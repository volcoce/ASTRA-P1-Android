"""Model-blind HST limb extraction and Gaia registration feasibility.

No planetary ephemeris is used. Absolute coordinates are diagnostic until
guide-star/spacecraft, parallax, limb/phase and covariance audits are complete.
"""
import csv
import hashlib
import io
import json
import pathlib
import sys
import urllib.parse
import urllib.request
import zipfile

import numpy as np
from scipy import ndimage as ndi
from scipy.optimize import least_squares
from scipy.spatial.distance import cdist
from astropy.io import fits
from astropy.wcs import WCS

PILOT_SHA = "f8bd4451b8d7baa72cd4acc08832c34ade0f974be8789064d35324380acc31a5"
GAIA = "https://gea.esac.esa.int/tap-server/tap/sync"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def disk_limb(image, dq, contrast_fraction=.20):
    """Fit the observed brightness-gradient limb, not a predicted position."""
    valid = np.isfinite(image) & (dq == 0)
    if valid.mean() < .75:
        raise ValueError("insufficient valid pixels")
    background = np.median(image[valid])
    noise = max(1e-8, 1.4826 * np.median(abs(image[valid] - background)))
    # Smooth using normalized weights so bad pixels are not artificial edges.
    weight = ndi.gaussian_filter(valid.astype(float), 1.5)
    smooth = ndi.gaussian_filter(np.where(valid, image-background, 0), 1.5) / np.maximum(weight, .01)
    # A noise-only threshold includes the scattered-light halo. Anchor the
    # initial radius to the observed bright disk, independently of ephemerides.
    threshold = max(10 * noise, contrast_fraction * np.percentile(smooth[valid], 99.5))
    labels, _ = ndi.label(ndi.binary_fill_holes(smooth > threshold))
    counts = np.bincount(labels.ravel())
    counts[0] = 0
    if counts.max() == 0:
        raise ValueError("no bright component")
    yy, xx = np.where(labels == counts.argmax())
    if len(xx) < 500:
        raise ValueError("no resolved disk")
    cx, cy = xx.mean(), yy.mean()
    radius = np.sqrt(len(xx)/np.pi)
    theta = np.linspace(0, 2*np.pi, 360, endpoint=False)
    radii = np.arange(.65*radius, 1.35*radius, .25)
    x = cx + np.cos(theta[:,None])*radii
    y = cy + np.sin(theta[:,None])*radii
    prof = ndi.map_coordinates(smooth, [y,x], order=1, mode="constant", cval=np.nan)
    w = ndi.map_coordinates(weight, [y,x], order=1, mode="constant", cval=0)
    grad = -np.gradient(prof, .25, axis=1)
    grad[(w < .6) | ~np.isfinite(grad)] = -np.inf
    idx = np.argmax(grad, axis=1)
    good = np.isfinite(grad[np.arange(len(theta)),idx]) & (idx > 0) & (idx < len(radii)-1)
    pts = np.column_stack((x[np.arange(len(theta)),idx], y[np.arange(len(theta)),idx]))[good]
    if len(pts) < 270 or any(np.sum(good[i:i+90]) < 45 for i in range(0,360,90)):
        raise ValueError("incomplete limb coverage")
    def residual(p):
        a,b,rx,ry,angle = p
        d = pts - [a,b]
        u = d[:,0]*np.cos(angle) + d[:,1]*np.sin(angle)
        v = -d[:,0]*np.sin(angle) + d[:,1]*np.cos(angle)
        return (np.hypot(u/rx,v/ry)-1)*radius
    fit = least_squares(residual, [cx,cy,radius,radius,0.0],
                        bounds=([cx-radius*.2,cy-radius*.2,radius*.65,radius*.65,-2*np.pi],
                                [cx+radius*.2,cy+radius*.2,radius*1.35,radius*1.35,2*np.pi]),
                        loss="soft_l1", f_scale=1.)
    if not fit.success:
        raise ValueError("limb fit failed")
    return fit.x, pts, residual(fit.x), noise, background


def point_sources(image, dq, fit, noise, background):
    """Conservative isolated compact peak candidates outside the planet."""
    yy,xx=np.indices(image.shape)
    outside=np.hypot(xx-fit[0],yy-fit[1]) > 1.5*max(fit[2:4])
    valid=(dq==0)&np.isfinite(image)&outside
    signal=np.where(valid,image-background,0.)
    small=ndi.gaussian_filter(signal,1.)
    large=ndi.gaussian_filter(signal,4.)
    peak=small-large
    mask=(peak==ndi.maximum_filter(peak, size=7)) & (peak>8*noise) & valid
    sources=[]
    for y,x in zip(*np.where(mask)):
        if not (5<=x<image.shape[1]-5 and 5<=y<image.shape[0]-5):
            continue
        sl=np.s_[y-3:y+4,x-3:x+4]
        if not valid[sl].all():
            continue
        a=np.maximum(signal[sl]-np.median(signal[sl]),0)
        if a.sum()<=0: continue
        X,Y=xx[sl],yy[sl]
        xc,yc=(a*X).sum()/a.sum(),(a*Y).sum()/a.sum()
        varx=(a*(X-xc)**2).sum()/a.sum()
        vary=(a*(Y-yc)**2).sum()/a.sum()
        cov=(a*(X-xc)*(Y-yc)).sum()/a.sum()
        eig=np.linalg.eigvalsh([[varx,cov],[cov,vary]])
        if eig[0]<.35 or eig[1]>5 or eig[1]/eig[0]>3: continue
        sources.append([float(xc),float(yc),float(peak[y,x])])
    return sorted(sources,key=lambda a:-a[2])


def gaia_query(ra,dec,out):
    # WCS field center used only to retrieve a generous cone, not as a target measurement.
    query=f"""SELECT source_id,ra,dec,ref_epoch,pmra,pmdec,parallax,
    ra_error,dec_error,pmra_error,pmdec_error,parallax_error,
    ra_dec_corr,ra_parallax_corr,ra_pmra_corr,ra_pmdec_corr,
    dec_parallax_corr,dec_pmra_corr,dec_pmdec_corr,
    parallax_pmra_corr,parallax_pmdec_corr,pmra_pmdec_corr,
    ruwe,phot_g_mean_mag,astrometric_params_solved
    FROM gaiadr3.gaia_source WHERE 1=CONTAINS(POINT('ICRS',ra,dec),
    CIRCLE('ICRS',{ra:.10f},{dec:.10f},0.02))"""
    body=urllib.parse.urlencode({"REQUEST":"doQuery","LANG":"ADQL","FORMAT":"csv","QUERY":query}).encode()
    with urllib.request.urlopen(urllib.request.Request(GAIA,data=body,headers={"User-Agent":"ASTRA-research/1.0"}),timeout=120) as r:
        raw=r.read(8*1024*1024+1)
    if len(raw)>8*1024*1024: raise ValueError("catalogue response too large")
    out.write_bytes(raw)
    (out.with_suffix(".request.json")).write_text(json.dumps({"url":GAIA,"adql":query,"response_sha256":sha(raw)},indent=2)+"\n")
    rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
    if not raw.decode("utf-8").splitlines()[0].lower().startswith("source_id"):
        raise ValueError("invalid Gaia response")
    return rows


def tangent(ra,dec,origin):
    # Small-field diagnostic, wrap-safe. Exact calibrated frame reduction is separate.
    return np.column_stack((((np.asarray(ra)-origin[0]+180)%360-180)*np.cos(np.deg2rad(origin[1]))*3600,
                            (np.asarray(dec)-origin[1])*3600))


def register(sources, rows, wcs, origin, year):
    """Proper-motion-only translation diagnostic; no final astrometric admission."""
    stars=[]
    for row in rows:
        try:
            if int(row["astrometric_params_solved"]) not in (31,95) or float(row["ruwe"])>1.4: continue
            ra,dec,epoch,pmra,pmdec=[float(row[k]) for k in ("ra","dec","ref_epoch","pmra","pmdec")]
            parallax=float(row["parallax"])
            if not np.isfinite([ra,dec,epoch,pmra,pmdec,parallax]).all(): continue
            # Keep parallax separately: not corrected for exact HST observer in this pilot.
            stars.append((row["source_id"],ra+(year-epoch)*pmra/(3.6e6*np.cos(np.deg2rad(dec))),
                          dec+(year-epoch)*pmdec/3.6e6,parallax))
        except (ValueError,TypeError,KeyError): continue
    info={"catalogue_quality_candidates":len(stars),"point_candidates":len(sources),
          "registration":"INSUFFICIENT_MATCHES","matches":[]}
    if len(stars)<3 or len(sources)<3: return info
    world=wcs.all_pix2world(np.array(sources)[:,:2],0)
    measured=tangent(world[:,0],world[:,1],origin)
    ref=tangent([x[1] for x in stars],[x[2] for x in stars],origin)
    d=cdist(measured,ref)
    nearest=d.argmin(axis=1)
    # Reciprocal nearest neighbors under a fixed 0.5 arcsec initial search radius.
    matches=[(i,j) for i,j in enumerate(nearest) if d[i,j]<.5 and d[:,j].argmin()==i]
    info["matches"]=[{"source_id":stars[j][0],"pixel":sources[i][:2],
                      "offset_arcsec":(ref[j]-measured[i]).tolist(),"parallax_mas":stars[j][3]}
                     for i,j in matches]
    if len(matches)<3:return info
    offsets=np.array([ref[j]-measured[i] for i,j in matches])
    shift=np.mean(offsets,axis=0)
    loo=np.array([offsets[i]-np.mean(np.delete(offsets,i,axis=0),axis=0) for i in range(len(offsets))])
    info.update(registration="PROVISIONAL_TRANSLATION_ONLY",offset_arcsec=shift.tolist(),
                loo_rms_arcsec=float(np.sqrt(np.mean(np.sum(loo**2,axis=1)))),
                absolute_covariance=None)
    return info


def selftest():
    # Blinded synthetic disk, independent of celestial coordinates.
    yy,xx=np.indices((256,256))
    center=np.array([129.3,124.7])
    r=np.hypot((xx-center[0])/41.,(yy-center[1])/38.)
    rng=np.random.default_rng(442)
    image=ndi.gaussian_filter(np.where(r<=1,1500.,0.),1.1)+rng.normal(0,2,(256,256))
    dq=np.zeros(image.shape,dtype=np.uint16)
    dq[100:102,100:104]=16
    fit,pts,res,_,_=disk_limb(image,dq)
    if np.linalg.norm(fit[:2]-center)>.3 or len(pts)<270:
        raise ValueError("synthetic limb regression failed")
    print("Synthetic limb regression PASS")


def main():
    selftest()
    archive=pathlib.Path(sys.argv[1])
    out=pathlib.Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
    if sha(archive.read_bytes())!=PILOT_SHA:raise ValueError("pilot ZIP identity mismatch")
    results=[]
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:raise ValueError("ZIP CRC mismatch")
        inventory=json.loads(z.read("pilot-inventory.json"))
        for r in inventory["records"]:
            name=r["uri"].split("/")[-1]
            if sha(z.read(name))!=r["sha256"]:raise ValueError("FITS identity mismatch")
            if not name.endswith("_flt.fits"):continue
            record={"root":r["root"],"target":r["target"],"source_sha256":r["sha256"],"primary_admitted":False}
            try:
                with fits.open(io.BytesIO(z.read(name)),memmap=False) as h:
                    im=np.array(h["SCI"].data,dtype=float);dq=h["DQ"].data
                    fit,pts,res,noise,bg=disk_limb(im,dq)
                    sensitivity = [disk_limb(im,dq,fraction)[0][:2] for fraction in (.15,.25)]
                    record['segmentation_sensitivity_pixel'] = max(float(np.linalg.norm(x-fit[:2])) for x in sensitivity)
                    w=WCS(h["SCI"].header,fobj=h)
                    if not w.has_celestial:raise ValueError("missing celestial WCS")
                    origin=w.all_pix2world([[fit[0],fit[1]]],0)[0]
                    sources=point_sources(im,dq,fit,noise,bg)
                    mid=(h[0].header["EXPSTART"]+h[0].header["EXPEND"])/2
                    with fits.open(io.BytesIO(z.read(r["root"][:-1]+"j_jif.fits"))) as jif:
                        record["guide_star_metadata"] = {k: str(jif[0].header[k]) for k in (
                            "GSD_ID","GSD_RA","GSD_DEC","GSD_MAG","GSD_FGS",
                            "GSR_ID","GSR_RA","GSR_DEC","GSR_MAG","GSR_FGS",
                            "TV2_RMS","TV3_RMS","T_GSFAIL","T_SGSTAR") if k in jif[0].header}
                    with fits.open(io.BytesIO(z.read(r["root"]+"_spt.fits"))) as spt:
                        record["spacecraft_metadata"] = {k: str(spt[0].header[k]) for k in (
                            "POSTNSTX","POSTNSTY","POSTNSTZ","VELOCSTX","VELOCSTY","VELOCSTZ",
                            "RA_V1","DEC_V1","PA_V3","VELABBRA") if k in spt[0].header}
                    record.update(mid_mjd_utc=mid,limb_center_pixel=fit[:2].tolist(),semiaxes_pixel=fit[2:4].tolist(),
                                  limb_points=len(pts),limb_rms_pixel=float(np.sqrt(np.mean(res**2))),
                                  wcs_center_diagnostic_deg=origin.tolist(),point_candidates=sources)
                    np.savetxt(out/(r["root"]+"-limb.csv"),np.column_stack((pts,res)),delimiter=",",header="x,y,residual_pixel",comments="")
                    try:
                        rows=gaia_query(*origin,out/(r["root"]+"-gaia.csv"))
                        record["gaia"]=register(sources,rows,w,origin,2000+(mid-51544.5)/365.25)
                    except Exception as e:
                        record["gaia"]={"registration":"CATALOGUE_ERROR","error":str(e)}
                    record["status"]="PIXEL_LIMB_MEASURED_NOT_ADMITTED"
            except Exception as e: record.update(status="REDUCTION_ERROR",error=str(e))
            results.append(record)
            (out/"report.json").write_text(json.dumps({"pilot_sha256":PILOT_SHA,"results":results,
                "primary_admitted_groups":{"7":0,"8":0},"decision":"INCONCLUSIVE"},indent=2,allow_nan=False)+"\n")
    print(json.dumps(results,allow_nan=False))
    if len(results)!=7 or any(r["status"]=="REDUCTION_ERROR" for r in results):raise SystemExit("pixel extraction incomplete")


if __name__=="__main__":
    main()
