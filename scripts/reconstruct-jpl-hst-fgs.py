"""Reconstruct conditional FGS attitude from actual guide-star V2/V3 samples.

No candidate planetary ephemeris. These are engineering diagnostics, not
calibrated absolute astrometry: catalogue cross-identification and telemetry
conventions must be audited before admission. Do not apply twice to GSC240 WCS.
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

import erfa
import numpy as np
from astropy.io import fits
from astropy.time import Time
from scipy.spatial.transform import Rotation

PILOT_SHA = "f8bd4451b8d7baa72cd4acc08832c34ade0f974be8789064d35324380acc31a5"
GAIA = "https://gea.esac.esa.int/tap-server/tap/sync"
MAS = np.pi / (180 * 3600 * 1000)
AU = 149597870.7
C = 299792.458
PARAM = ["ra", "dec", "parallax", "pmra", "pmdec"]
ERROR = [p+"_error" for p in PARAM]
CORR = [(i,j,PARAM[i]+"_"+PARAM[j]+"_corr") for i in range(5) for j in range(i+1,5)]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def unit(ra, dec):
    a,d = np.deg2rad([ra,dec])
    return np.array([np.cos(a)*np.cos(d),np.sin(a)*np.cos(d),np.sin(d)])


def normalize(v):
    return v / np.linalg.norm(v)


def separation(a,b):
    return np.arctan2(np.linalg.norm(np.cross(a,b)),a@b)/MAS/1000


def radec(v):
    return [float(np.rad2deg(np.arctan2(v[1],v[0]))%360),
            float(np.rad2deg(np.arctan2(v[2],np.hypot(*v[:2]))))]


def basis(ra,dec):
    a,d=np.deg2rad([ra,dec])
    return np.array([[-np.sin(a),np.cos(a),0],
                     [-np.cos(a)*np.sin(d),-np.sin(a)*np.sin(d),np.cos(d)]])


def covariance(row):
    e=np.array([float(row[k]) for k in ERROR])
    if not np.isfinite(e).all() or np.any(e<=0): raise ValueError("invalid Gaia errors")
    corr=np.eye(5)
    for i,j,key in CORR: corr[i,j]=corr[j,i]=float(row[key])
    if not np.isfinite(corr).all() or np.linalg.eigvalsh(corr).min()<=0:raise ValueError("invalid Gaia covariance")
    return corr*np.outer(e,e)


def catalogue_vector(row, year, delta, pos=None, vel=None):
    ra,dec,parallax,pmra,pmdec=[float(row[k]) for k in PARAM]
    dt=year-float(row["ref_epoch"])
    tangent=basis(ra,dec)
    # First-order tangent-plane motion, with Gaia RA*cos(dec) convention.
    v=normalize(unit(ra,dec)+MAS*((delta[0]+dt*(pmra+delta[3]))*tangent[0]+
                               (delta[1]+dt*(pmdec+delta[4]))*tangent[1]))
    if pos is not None:
        v=normalize(v-MAS*(parallax+delta[2])*pos)
    if vel is not None:
        # Exact special-relativistic aberration; solar deflection not included.
        beta=vel/C
        gamma=1/np.sqrt(1-beta@beta)
        dot=v@beta
        v=normalize((v/gamma+beta+gamma/(gamma+1)*dot*beta)/(1+dot))
    return v


def query(stars, out):
    clauses=["1=CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',%.10f,%.10f,0.02))"%(s["ra"],s["dec"]) for s in stars]
    fields=["source_id","ref_epoch",*PARAM,*ERROR,*[x[2] for x in CORR],
            "ruwe","phot_g_mean_mag","astrometric_params_solved","duplicated_source"]
    adql="SELECT "+",".join(fields)+" FROM gaiadr3.gaia_source WHERE "+" OR ".join(clauses)
    body=urllib.parse.urlencode({"REQUEST":"doQuery","LANG":"ADQL","FORMAT":"csv","QUERY":adql}).encode()
    write(out/"gaia-request.json",{"url":GAIA,"adql":adql,"request_sha256":sha(body)})
    with urllib.request.urlopen(urllib.request.Request(GAIA,data=body,headers={"User-Agent":"ASTRA-research/1.0"}),timeout=120) as r:
        raw=r.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:raise ValueError("catalogue response too large")
    (out/"gaia-guides.csv").write_bytes(raw)
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8")))
    if not reader.fieldnames or set(fields)-set(reader.fieldnames):raise ValueError("incomplete Gaia response")
    return list(reader),sha(raw)


def crossmatch(star,rows,year):
    nominal=unit(star["ra"],star["dec"])
    candidates=[]
    rejected=[]
    for row in rows:
        try:
            ref=unit(float(row["ra"]),float(row["dec"]))
            refdist=separation(nominal,ref)
            if refdist>10:continue
            reasons=[]
            try:
                now=catalogue_vector(row,year,np.zeros(5))
                dist=separation(nominal,now)
                if not np.isfinite(dist): raise ValueError("nonfinite propagated position")
            except (ValueError,TypeError,KeyError):
                dist=None
                reasons.append("missing_motion_or_parallax")
            if min(refdist,dist if dist is not None else refdist)>2:continue
            if int(row["astrometric_params_solved"]) not in (31,95):reasons.append("unsupported_astrometric_solution")
            if not np.isfinite(float(row["ruwe"])) or float(row["ruwe"])>1.4:reasons.append("ruwe")
            if row["duplicated_source"].lower() in ("true","1","t"):reasons.append("duplicated_source")
            mag=float(row["phot_g_mean_mag"])
            if not np.isfinite(mag) or abs(mag-star["mag"])>2:reasons.append("magnitude")
            try:covariance(row)
            except (ValueError,TypeError,KeyError):reasons.append("covariance")
            item={"row":row,"separation_observation_arcsec":None if dist is None else float(dist),
                  "separation_reference_arcsec":float(refdist),"magnitude_difference":mag-star["mag"]}
            if reasons:rejected.append({**item,"reasons":reasons})
            else:candidates.append(item)
        except (ValueError,TypeError,KeyError):continue
    return candidates,rejected


def rotation(body, sky):
    # No scale or reflection fitted. Two non-collinear directions fix a rotation.
    if separation(body[0],body[1])<60:raise ValueError("degenerate guide geometry")
    rot,_=Rotation.align_vectors(np.asarray(sky),np.asarray(body))
    return rot


def reconstruct(body, rows, year, pos, vel):
    def solve(delta):
        return rotation(body,[catalogue_vector(row,year,delta[5*i:5*i+5],pos,vel) for i,row in enumerate(rows)])
    zero=np.zeros(10)
    r=solve(zero)
    # Jacobian in inertial infinitesimal rotation components, milliarcsec.
    jac=np.empty((3,10))
    for k in range(10):
        step=zero.copy();step[k]=.1
        jac[:,k]=(solve(step)*solve(-step).inv()).as_rotvec()/(2*.1*MAS)
    c=np.zeros((10,10));c[:5,:5]=covariance(rows[0]);c[5:,5:]=covariance(rows[1])
    cr=jac@c@jac.T
    v1=r.apply([1.,0.,0.]); ra,dec=radec(v1); east,north=basis(ra,dec)
    # d(v1)=rotation-vector cross v1; project to local sky.
    projection=np.array([np.cross(v1,east),np.cross(v1,north),v1])
    local=projection@cr@projection.T
    v3=r.apply([0.,0.,1.])
    sky=[catalogue_vector(row,year,np.zeros(5),pos,vel) for row in rows]
    return {"v1_ra_dec_deg":[ra,dec],"v3_pa_deg":float(np.rad2deg(np.arctan2(v3@east,v3@north))%360),
            "rotation_matrix":r.as_matrix().tolist(),"guide_separation_closure_arcsec":float(separation(*sky)-separation(*body)),
            "guide_fit_residual_arcsec":[float(separation(a,b)) for a,b in zip(r.apply(body),sky)],
            "gaia_only_covariance_east_north_roll_mas2":local.tolist(),
            "gaia_only_sigma_east_north_roll_mas":np.sqrt(np.maximum(np.diag(local),0)).tolist()}


def selftest():
    b=np.array([unit(.2,0),unit(-.2,.01)])
    truth=Rotation.from_euler("zyx",[50,20,60],degrees=True)
    r=rotation(b,truth.apply(b))
    if (r*truth.inv()).magnitude()>1e-10:raise ValueError("rotation regression")
    # Verify RA wrap, positive covariance and sensitivity to proper motion.
    row=dict(zip(PARAM,[359.99,10,5,20,-30]))
    row.update(ref_epoch=2016.)
    row.update({k:1. for k in ERROR});row.update({x[2]:0. for x in CORR})
    if not np.allclose(covariance(row),np.eye(5)):raise ValueError("covariance regression")
    v=catalogue_vector(row,2026,np.zeros(5))
    if abs(separation(v,unit(row["ra"],row["dec"]))-np.hypot(.2,.3))>1e-6:raise ValueError("motion regression")
    print("Synthetic rotation, covariance and motion tests PASS",flush=True)


def main():
    selftest()
    archive=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
    if sha(archive.read_bytes())!=PILOT_SHA:raise ValueError("wrong pilot ZIP")
    observations=[];stars=[]
    with zipfile.ZipFile(archive) as z:
        if z.testzip():raise ValueError("CRC failure")
        inventory=json.loads(z.read("pilot-inventory.json"))
        for rec in inventory["records"]:
            name=rec["uri"].split("/")[-1]
            if sha(z.read(name))!=rec["sha256"]:raise ValueError("wrong product hash")
            if not name.endswith("_flt.fits"):continue
            root=rec["root"]
            with fits.open(io.BytesIO(z.read(name))) as h:
                start,end=[float(h[0].header[k]) for k in ("EXPSTART","EXPEND")]
                frame=h[0].header.get("REFFRAME")
                moving=bool(h[0].header.get("MTFLAG",False))
            with fits.open(io.BytesIO(z.read(root[:-1]+"j_jif.fits"))) as h:
                g=h[0].header
                guides=[{"id":str(g[k+"_ID"]).strip(),"ra":float(g[k+"_RA"]),"dec":float(g[k+"_DEC"]),"mag":float(g[k+"_MAG"])}
                         for k in ("GSD","GSR") if str(g[k+"_ID"]).strip()]
                stars.extend(guides)
                flags={k:bool(g.get(k,False)) for k in ("T_GSFAIL","T_SGSTAR","T_TLMPRB","T_NOTLM")}
            with fits.open(io.BytesIO(z.read(root+"_spt.fits"))) as h:
                s=h[0].header
                pos=[float(s["POSTNST"+k]) for k in "XYZ"]
                vel=[float(s["VELOCST"+k]) for k in "XYZ"]
                old=[float(s[k]) for k in ("RA_V1","DEC_V1","PA_V3")]
            with fits.open(io.BytesIO(z.read(root[:-1]+"j_jit.fits"))) as h:
                d=h["jit"].data
                keys=["Seconds","V2_dom","V3_dom","V2_roll","V3_roll","RA","DEC","Roll","TakeData","SlewFlag","Recenter"]
                samples=[{k:float(row[k]) for k in keys} for row in d]
            observations.append(dict(root=root,target=rec["target"],start_mjd_utc=start,end_mjd_utc=end,
                                     reference_frame=frame,moving_target=moving,guides=guides,flags=flags,spt_position_km=pos,
                                     spt_velocity_km_s=vel,spt_attitude_deg=old,telemetry=samples))
    write(out/"telemetry.json",observations)
    rows,rawsha=query(stars,out)
    results=[]
    for obs in observations:
        result={"root":obs["root"],"target":obs["target"],"primary_admitted":False,
                "full_covariance":None,"status":"UNAVAILABLE","guides":[],"samples":[],"moving_slew_diagnostic_samples":[]}
        mid=Time((obs["start_mjd_utc"]+obs["end_mjd_utc"])/2,format="mjd",scale="utc")
        for star in obs["guides"]:
            candidates,rejected=crossmatch(star,rows,mid.tdb.jyear)
            result["guides"].append({"input":star,"candidate_count":len(candidates),"candidates":candidates,"rejected_nearby":rejected})
        if len(obs["guides"])!=2 or any(obs["flags"].values()):
            result["reason"]="single guide or flagged acquisition/telemetry; full attitude not identifiable"
        elif any(g["candidate_count"]!=1 for g in result["guides"]):
            result["reason"]="Gaia cross-identification not unique"
        else:
            matched=[g["candidates"][0]["row"] for g in result["guides"]]
            if matched[0]["source_id"]==matched[1]["source_id"]:raise ValueError("duplicate guide match")
            for sample in obs["telemetry"]:
                if sample["TakeData"]!=1 or sample["Recenter"]:continue
                if sample["SlewFlag"] and not obs["moving_target"]:continue
                # The STScI handbook states type-51 moving-target tracking is
                # expected to set SLEWING. Preserve the original strict sample
                # gate and report these bins separately as an unverified diagnostic.
                bucket="moving_slew_diagnostic_samples" if sample["SlewFlag"] else "samples"
                if not np.isfinite(list(sample.values())).all():continue
                coords=[[sample["V2_dom"],sample["V3_dom"]],[sample["V2_roll"],sample["V3_roll"]]]
                if np.max(np.abs(coords))>1500:continue
                body=np.array([unit(v2/3600,v3/3600) for v2,v3 in coords])
                # JIT samples are 3 s bins. Use exposure midpoint for the
                # catalogue and SPT observer state approximation, not precise timing.
                nominal=[unit(g["ra"],g["dec"]) for g in obs["guides"]]
                pvh,pvb=erfa.epv00(mid.tdb.jd1,mid.tdb.jd2)
                pos=pvb[0]+np.asarray(obs["spt_position_km"])/AU
                vel=pvb[1]*AU/86400+np.asarray(obs["spt_velocity_km_s"])
                result[bucket].append({"seconds":sample["Seconds"],"slew_flag":sample["SlewFlag"],
                    "nominal_guide_separation_closure_arcsec":float(separation(*nominal)-separation(*body)),
                    "nominal_v1_deg":radec(rotation(body,nominal).apply([1,0,0])),
                    "gaia_barycentric":reconstruct(body,matched,mid.tdb.jyear,None,None),
                    "gaia_parallax_aberration_trial":reconstruct(body,matched,mid.tdb.jyear,pos,vel)})
            if result["samples"]:
                result["status"]="CONDITIONAL_ATTITUDE_DIAGNOSTIC"
                result["reason"]="V2/V3 calibration, velocity-aberration convention, SPT frame/time and cross-star systematics not independently certified"
            elif result["moving_slew_diagnostic_samples"]:
                result["status"]="MOVING_TRACK_DIAGNOSTIC_ONLY"
                result["reason"]="moving-target slew flag present; no strict stationary sample, engineering convention not certified"
            else:result["reason"]="no valid dual-guide telemetry samples"
        results.append(result)
    write(out/"report.json",{"pilot_sha256":PILOT_SHA,"gaia_sha256":rawsha,"results":results,
         "primary_admitted_groups":{"7":0,"8":0},"decision":"INCONCLUSIVE",
         "uncertainty":"Formal Gaia 5x5 covariance only, independent stars conditional on fixed telemetry and assumed observer state. Unknown FGS alignment, jitter covariance, parallax/aberration conventions and cross-star systematics; not total covariance. No planetary ephemeris used."})
    print(json.dumps([{"root":r["root"],"status":r["status"],"samples":len(r["samples"]),"moving_diagnostic_samples":len(r["moving_slew_diagnostic_samples"]),"guide_counts":[g["candidate_count"] for g in r["guides"]]} for r in results]),flush=True)


if __name__=="__main__":
    main()
