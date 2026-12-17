"""Prospective short-exposure field acquisition and training-only detectability.
Reuse original acquisition, prior-WCS and forced ePSF diagnostic helpers.
No registration or reserved Gaia coordinate analysis.
"""
import csv
import importlib.util
import io
import json
import pathlib
import re
import sys
import tempfile
import zipfile
from collections import Counter
from datetime import datetime, timezone

import numpy as np
from astropy.io import fits
from astropy.time import Time
from astropy.wcs import WCS
from photutils.psf import GriddedPSFModel

ROOT=pathlib.Path(__file__).resolve().parents[1]
P=ROOT/"tests/fixtures/jpl-hst-short-control-v1.json"
CFG=json.loads(P.read_text())
S=CFG["selection"]


def load(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/"scripts"/file)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


acq=load("acq","acquire-jpl-hst-fixed-control.py")
det=load("det","audit-jpl-hst-omega-cen-detectability.py")
v=det.v
sha,write=det.sha,det.write


def eligible(r,p):
    root=str(r.get("obs_id","")).lower()
    target=re.sub(r"[^A-Z0-9]","",str(r.get("target_name","")).upper())
    t=det.number(r.get("t_exptime"))
    lo,hi=det.number(r.get("t_min")),det.number(r.get("t_max"))
    if not re.fullmatch(S["root_regex"],root):return "not individual exposure"
    if target!=p["target"]:return "target mismatch"
    if r.get("dataRights")!="PUBLIC":return "not public"
    if r.get("filters")!=S["filter"]:return "filter mismatch"
    if t is None or not S["exptime_min_s"]<=t<=S["exptime_max_s"]:return "exposure time outside registered interval"
    if lo is None or hi is None or hi<=lo:return "invalid epoch"
    return None


def read_header(stream):
    blocks=[]
    for _ in range(CFG["discovery_amendment"]["max_header_blocks"]):
        block=stream.read(2880)
        if len(block)!=2880:raise ValueError("truncated FITS primary header")
        blocks.append(block)
        if len(blocks)==1 and block[:8]!=b"SIMPLE  ":
            raise ValueError("not a primary FITS HDU")
        if any(block[i:i+8]==b"END     " for i in range(0,2880,80)):
            return b"".join(blocks)
    raise ValueError("FITS header block ceiling")


def replay_members(archive,metadata):
    expected=CFG["telemetry_amendment"]["failed_member_selection_sha256"]
    if sha(archive.read_bytes())!=expected:raise ValueError("wrong member-discovery archive")
    product_rows=[]
    with zipfile.ZipFile(archive) as z:
        if z.testzip():raise ValueError("member-discovery ZIP CRC")
        failed=json.loads(z.read("selection.json"))
        if failed["selected"] or not failed["discovery_complete"]:
            raise ValueError("expected complete header audit with empty product selection")
        for name in z.namelist():
            p=pathlib.PurePosixPath(name)
            if p.is_absolute() or ".." in p.parts:raise ValueError("unsafe archive member")
            if not name.startswith("metadata/") or name.endswith("/"):continue
            raw=z.read(name)
            if name.endswith(".json") and not name.endswith(".meta.json"):
                meta=json.loads(z.read(name[:-5]+".meta.json"))
                if sha(raw)!=meta["response_sha256"]:
                    raise ValueError("frozen metadata response mismatch")
                if "member-products-" in name:product_rows.extend(json.loads(raw)["data"])
            dest=metadata.joinpath(*p.parts[1:])
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(raw)
        headers={}
        for r in failed["ledger"]:
            if "primary_header_sha256" not in r:continue
            root=r["root"]
            raw=z.read("metadata/headers/"+root+".header")
            if sha(raw)!=r["primary_header_sha256"] or root in headers:
                raise ValueError("frozen individual header mismatch")
            headers[root]=(fits.Header.fromstring(raw.decode("ascii"),sep=""),sha(raw))
        roots={m.group(1) for r in product_rows if (m:=re.search(r"/(i[a-z0-9]{8})_flc\.fits$",str(r.get("dataURI","")).lower()))}
        if set(headers)!=roots:raise ValueError("member header coverage mismatch")
    products={}
    for r in product_rows:
        uri=r.get("dataURI")
        if not uri:continue
        if uri in products and any(products[uri].get(k)!=r.get(k) for k in ("size","dataRights","proposal_id")):
            raise ValueError("conflicting duplicate product identity")
        products[uri]=r
    return failed,headers,products


def resolve(products,name):
    options=[(uri,val) for uri,val in products.items()
             if uri.lower().endswith("/"+name) and val.get("dataRights")=="PUBLIC"
             and val.get("size") is not None and 0<int(val["size"])<=S["max_bytes_per_product"]]
    if len(options)!=1:return None
    uri,val=options[0]
    return {"filename":name,"uri":uri,"size":int(val["size"])}


def discover(out,archive):
    out.mkdir(parents=True,exist_ok=True)
    metadata=out/"metadata"
    metadata.mkdir(exist_ok=True)
    failed,headers,products=replay_members(archive,metadata)
    ledger=[r for r in failed["ledger"] if "root" not in r]
    selected=[]
    for p in CFG["programs"]:
        visits={}
        for root,(head,hdigest) in sorted(headers.items()):
            if str(head["PROPOSID"])!=p["id"]:continue
            if str(head["ROOTNAME"]).lower()!=root or head["INSTRUME"]!="WFC3" or head["DETECTOR"]!="UVIS":
                raise ValueError("header root/instrument mismatch")
            row={"obs_id":root,"target_name":head["TARGNAME"],"dataRights":"PUBLIC","filters":head["FILTER"],
                 "t_exptime":float(head["EXPTIME"]),"t_min":float(head["EXPSTART"]),"t_max":float(head["EXPEND"])}
            reason=eligible(row,p)
            if head.get("MTFLAG",False):reason="moving target"
            summary={"program":p["id"],"root":root,"primary_header_sha256":hdigest,"metadata":row}
            if reason:
                ledger.append({**summary,"reason":reason})
                continue
            asn=str(head.get("ASN_ID","")).strip().lower()
            jit,jif=root[:-1]+"j_jit.fits",root[:-1]+"j_jif.fits"
            scope="member"
            if resolve(products,jit) is None or resolve(products,jif) is None:
                if not re.fullmatch(S["root_regex"],asn) or asn[:6]!=root[:6]:
                    ledger.append({**summary,"reason":"invalid association telemetry identity"})
                    continue
                jit,jif=asn+"_jit.fits",asn+"_jif.fits"
                scope="association_member_extension"
            names=[root+"_flc.fits",root+"_spt.fits",jit,jif]
            matched=[resolve(products,n) for n in names]
            if any(x is None for x in matched):
                ledger.append({**summary,"reason":"missing/ambiguous/oversize product"})
                continue
            visit=root[:6]
            visits.setdefault(visit,[]).append({"root":root,"visit":visit,"program":p["id"],"target":p["target"],
                "filter":S["filter"],"exptime_s":row["t_exptime"],"start_mjd_utc":row["t_min"],
                "end_mjd_utc":row["t_max"],"primary_header_sha256":hdigest,"products":matched,
                "telemetry":{"scope":scope,"association_id":asn,"jit":jit,"jif":jif}})
            ledger.append({**summary,"reason":"eligible individual member","telemetry_scope":scope,"association_id":asn})
        groups=sorted(visits.items(),key=lambda g:(min(r["start_mjd_utc"] for r in g[1]),g[0]))
        for i,(_,group) in enumerate(groups):
            group.sort(key=lambda r:(abs(r["exptime_s"]-10),r["start_mjd_utc"],r["root"]))
            if i<p["max_visits"]:
                selected.append(group[0]);group=group[1:]
            for r in group:
                ledger.append({"program":p["id"],"root":r["root"],"reason":"not first ranked exposure or visit budget"})
        print(json.dumps({"program":p["id"],"eligible_visits":len(visits),"selected":sum(r["program"]==p["id"] for r in selected)}),flush=True)
    size=sum(p["size"] for r in selected for p in r["products"])
    write(out/"selection.json",{"manifest_sha256":sha(P.read_bytes()),"selected":selected,"ledger":ledger,
        "planned_bytes":size,"discovery_complete":True,"retrieved_utc":datetime.now(timezone.utc).isoformat()})
    if not selected or size>S["max_total_bytes"]:
        raise ValueError("empty selection or size budget exceeded; frozen selection retained")
    print(json.dumps({"selected":len(selected),"planned_bytes":size,"roots":[r["root"] for r in selected]}),flush=True)


def member_extension(h,root,program):
    if str(h[0].header.get("PROPOSID","")).strip()!=program:
        raise ValueError("telemetry proposal mismatch")
    accepted={root.lower(),root[:-1].lower()+"j"}
    found=[(i,x.header) for i,x in enumerate(h) if i>0 and
           (str(x.header.get("EXPNAME","")).strip().lower() in accepted or
            str(x.header.get("ROOTNAME","")).strip().lower() in accepted)]
    if len(found)!=1:raise ValueError("no unique member telemetry extension")
    return found[0]


def guide_telemetry(source,r):
    root,program=r["root"],r["program"]
    t=r["telemetry"]
    record={"scope":t["scope"],"association_id":t["association_id"]}
    for kind in ("jit","jif"):
        with fits.open(source/"fits"/t[kind]) as h:
            idx,ext=member_extension(h,root,program)
            record[kind+"_extension"]=idx
            record[kind+"_expname"]=str(ext.get("EXPNAME","")).strip()
            if kind=="jit":continue
            guides=[];guide_records=[]
            for key in ("GSD","GSR"):
                keys=[key+"_ID",key+"_RA",key+"_DEC"]
                if all(k in ext for k in keys):
                    header=ext;provenance="member_extension"
                elif bool(ext.get("INHERIT",False)) and all(k in h[0].header for k in keys):
                    header=h[0].header;provenance="inherited_association_header"
                else:
                    continue
                if not str(header[keys[0]]).strip():continue
                ra,dec=float(header[keys[1]]),float(header[keys[2]])
                if not np.isfinite([ra,dec]).all() or not (0<=ra<360 and -90<=dec<=90):
                    raise ValueError("invalid guide coordinates")
                guides.append(v.fgs.unit(ra,dec))
                guide_records.append({"kind":key,"id":str(header[keys[0]]).strip(),"provenance":provenance})
            if not guides:raise ValueError("no identified guide star for exclusion")
            record["guides"]=guide_records
    return guides,record


def selection(source):
    raw=(source/"selection.json").read_bytes()
    sel=json.loads(raw)
    if sel["manifest_sha256"]!=sha(P.read_bytes()):
        raise ValueError("selection protocol mismatch")
    rows=sel["selected"]
    if not sel.get("discovery_complete") or not rows or len({r["visit"] for r in rows})!=len(rows):
        raise ValueError("empty or duplicated visits")
    return raw,rows


def acquire(source):
    raw,rows=selection(source)
    (source/"fits").mkdir(exist_ok=True)
    results=[]
    for r in rows:
        for p in r["products"]:
            path=source/"fits"/p["filename"]
            try:
                entry=acq.fetch_product(p["uri"],path,p["size"],S["max_bytes_per_product"])
                if p["filename"]==r["root"]+"_flc.fits":
                    with path.open("rb") as stream:
                        if sha(read_header(stream))!=r["primary_header_sha256"]:
                            raise ValueError("acquired FLC primary header changed since selection")
                entry["status"]="retrieved"
            except Exception as e:
                entry={"uri":p["uri"],"status":"error","error":str(e)}
                path.unlink(missing_ok=True)
            results.append({"root":r["root"],"filename":p["filename"],**entry})
            write(source/"inventory.json",{"selection_sha256":sha(raw),"products":results})
    print(json.dumps({"products":len(results),"retrieved":sum(p["status"]=="retrieved" for p in results),
        "bytes":sum(p.get("bytes",0) for p in results)}),flush=True)
    if any(p["status"]!="retrieved" for p in results):
        raise ValueError("acquisition incomplete; no substitution")


def verify(source):
    raw,rows=selection(source)
    inv=json.loads((source/"inventory.json").read_bytes())
    if inv["selection_sha256"]!=sha(raw):
        raise ValueError("inventory mismatch")
    expected={p["filename"]:p for r in rows for p in r["products"]}
    if len(expected)!=4*len(rows) or set(expected)!={p["filename"] for p in inv["products"]} or len(inv["products"])!=len(expected):
        raise ValueError("product set mismatch")
    for p in inv["products"]:
        b=(source/"fits"/p["filename"]).read_bytes()
        e=expected[p["filename"]]
        if p["status"]!="retrieved" or p["uri"]!=e["uri"] or len(b)!=e["size"] or len(b)!=p["bytes"] or sha(b)!=p["sha256"]:
            raise ValueError("frozen product mismatch "+p["filename"])
    return rows


def valid_hdul(h,r):
    ph=h[0].header
    exptime=float(ph["EXPTIME"])
    if ph.get("MTFLAG",False) or ph["FILTER"]!=S["filter"] or not S["exptime_min_s"]<=exptime<=S["exptime_max_s"]:
        raise ValueError("unexpected exposure in FITS")
    if abs(exptime-r["exptime_s"])>0.1:
        raise ValueError("archive/FITS exposure time mismatch")
    science=[c for c in h if c.name=="SCI" and c.data is not None]
    if len(science)!=2 or {int(c.header["CCDCHIP"]) for c in science}!={1,2} or any(c.data.shape!=(2051,4096) for c in science):
        raise ValueError("not full-frame dual-chip UVIS")
    for c in science:
        if any(float(c.header.get(k,d))!=d for k,d in (("LTM1_1",1),("LTM2_2",1),("LTM1_2",0),("LTM2_1",0))):
            raise ValueError("non-unit LTM")
    return science


def prior(source,r,tmp):
    root=r["root"]
    return v.prepare_prior(source/"fits"/(root+"_flc.fits"),pathlib.Path(tmp)/(root+"_flc.fits"))


def origin_coverage(h,science):
    c=science[0]
    w=WCS(c.header,fobj=h)
    origin=w.all_pix2world([[c.data.shape[1]/2,c.data.shape[0]/2]],0)[0].tolist()
    maxdist=[]
    for c in science:
        ny,nx=c.data.shape
        # Same sampled detector boundary as the earlier audit.
        edges=WCS(c.header,fobj=h).all_pix2world(det.audit.perimeter(nx,ny),0)
        d=det.audit.sep(edges,np.broadcast_to(origin,edges.shape))
        maxdist.append(float(d.max()))
    return origin,maxdist


def previous(archive):
    expected="22451716032c8aa56f40415d0952501e807715d514787382238490678de3d3ae"
    if sha(archive.read_bytes())!=expected:raise ValueError("wrong prior Gaia archive")
    ids=set();centers=[]
    with zipfile.ZipFile(archive) as z:
        if z.testzip():raise ValueError("prior Gaia ZIP CRC")
        for root in ("ifi402ncq","ifi401dxq","ifi403n2q","ifmh01hiq","ifmh02qiq","ifmh03qtq","ifk901urq"):
            raw=z.read(root+"-gaia.csv")
            req=json.loads(z.read(root+"-gaia.request.json"))
            if sha(raw)!=req["response_sha256"]:raise ValueError("prior Gaia hash mismatch")
            m=re.search(r"CIRCLE\('ICRS',([-.\d]+),([-.\d]+),([-.\d]+)\)",req["adql"])
            if not m:raise ValueError("prior cone missing")
            centers.append(list(map(float,m.groups()[:2])))
            # Identity exclusion only; never convert reserved positions or photometry.
            ids.update(r["source_id"] for r in csv.DictReader(io.StringIO(raw.decode())))
    return ids,np.asarray(centers)


def gaia(source,old,out):
    out.mkdir(parents=True,exist_ok=True)
    rows=verify(source);ids,centers=previous(old)
    records=[]
    for r in rows:
        root=r["root"]
        entry={"root":root}
        try:
            _,entry["telemetry"]=guide_telemetry(source,r)
            with tempfile.TemporaryDirectory() as tmp:
                path,prov=prior(source,r,tmp)
                entry["prior"]=prov
                if path is None:raise ValueError("no independent a priori headerlet")
                with fits.open(path,memmap=False) as h:
                    science=valid_hdul(h,r)
                    origin,dist=origin_coverage(h,science)
                    separation=float(det.audit.sep(centers,np.broadcast_to(origin,centers.shape)).min())
                    entry.update(origin=origin,max_footprint_arcsec=dist,old_cone_min_separation_arcsec=separation)
                    if max(dist)>252 or separation<=504:
                        raise ValueError("Gaia cone incomplete or prior field overlaps")
                    catalogue=v.query(origin,out/(root+"-gaia.csv"))
                    overlap=len(ids & {x["source_id"] for x in catalogue})
                    if overlap:raise ValueError("previous Gaia ID overlap")
                    entry.update(status="READY",raw_count=len(catalogue),overlap_count=overlap,
                        response_sha256=sha((out/(root+"-gaia.csv")).read_bytes()))
        except Exception as e:
            entry.update(status="UNUSABLE",error=str(e))
        records.append(entry)
        write(out/"gaia-ledger.json",{"selection_sha256":sha((source/"selection.json").read_bytes()),"results":records})
        print(json.dumps(entry),flush=True)


def screen(row):
    f=row["photometry"]["strict"]
    d=row["nearest_v1_detection_px"]
    return f is not None and f["snr"]>=8 and f["reduced_chi2"]<=10 and d is not None and d<=3


def audit(source,gaia_dir,psf,out):
    out.mkdir(parents=True,exist_ok=True)
    rows=verify(source)
    if sha(psf.read_bytes())!=CFG["psf"]["sha256"]:raise ValueError("PSF mismatch")
    g=json.loads((gaia_dir/"gaia-ledger.json").read_bytes())
    if g["selection_sha256"]!=sha((source/"selection.json").read_bytes()):raise ValueError("Gaia selection mismatch")
    entries={r["root"]:r for r in g["results"]}
    if set(entries)!={r["root"] for r in rows}:raise ValueError("Gaia ledger scope mismatch")
    models={chip:GriddedPSFModel.read(str(psf),format="stdpsf",detector_id=3-chip) for chip in (1,2)}
    report={"protocol_sha256":sha(P.read_bytes()),"selection_sha256":g["selection_sha256"],"psf_sha256":sha(psf.read_bytes()),
        "results":[],"planet_admission":0,"instrument_covariance":None,"registration_performed":False}
    for r in rows:
        root=r["root"]
        item={"root":root,"visit":r["visit"],"program":r["program"],"exptime_s":r["exptime_s"],"chips":[]}
        try:
            entry=entries[root]
            if entry["status"]!="READY":raise ValueError(entry.get("error","Gaia acquisition failed"))
            raw=(gaia_dir/(root+"-gaia.csv")).read_bytes()
            req=json.loads((gaia_dir/(root+"-gaia.request.json")).read_bytes())
            if sha(raw)!=req["response_sha256"] or sha(raw)!=entry["response_sha256"]:raise ValueError("Gaia hash mismatch")
            training=[q for q in csv.DictReader(io.StringIO(raw.decode())) if v.split(q["source_id"])=="train"]
            guides,telemetry=guide_telemetry(source,r)
            if telemetry!=entry["telemetry"]:raise ValueError("telemetry provenance changed")
            item["telemetry"]=telemetry
            with tempfile.TemporaryDirectory() as tmp:
                path,prov=prior(source,r,tmp)
                if path is None or prov!=entry["prior"]:raise ValueError("prior changed")
                with fits.open(path,memmap=False) as h:
                    science=valid_hdul(h,r)
                    origin,dist=origin_coverage(h,science)
                    if origin!=entry["origin"] or max(dist)>252:raise ValueError("geometry changed")
                    ph=h[0].header
                    mid=(ph["EXPSTART"]+ph["EXPEND"])/2
                    year=Time(mid,format="mjd",scale="utc").tdb.jyear
                    catalogue,excluded=v.catalogue(training,year,guides)
                    accepted={s[0]:s[1] for s in catalogue}
                    item.update(raw_training_count=len(training),quality_training_count=len(accepted),
                        guide_training_excluded_count=len(excluded),prior=prov,gaia_response_sha256=sha(raw))
                    usable=set()
                    for c in science:
                        ext,chip=int(c.header["EXTVER"]),int(c.header["CCDCHIP"])
                        result,details=det.chip_audit(h,ext,training,accepted,models[chip])
                        passing=[q["source_id"] for q in details["quality_propagated"] if screen(q)]
                        usable.update(passing)
                        result["prospective_screen_count"]=len(passing)
                        item["chips"].append(result)
                        write(out/f"{root}-sci{ext}-forced.json",details)
                    item["prospective_screen_count"]=len(usable)
                    item["status"]="SCREEN_PASS" if len(usable)>=10 else "INSUFFICIENT_DETECTABILITY"
        except Exception as e:
            item.update(status="UNUSABLE",error=str(e))
        report["results"].append(item)
        report["passing_visits"]=sum(x["status"]=="SCREEN_PASS" for x in report["results"])
        report["status"]="READY_FOR_SEPARATE_PREREGISTRATION" if report["passing_visits"]>=2 else "INCONCLUSIVE"
        write(out/"report.json",report)
        print(json.dumps(item,allow_nan=False),flush=True)
    print(json.dumps({"status":report["status"],"passing_visits":report["passing_visits"],"selected_visits":len(rows)}),flush=True)


def selftest():
    det.selftest()
    r={"photometry":{"strict":{"snr":8,"reduced_chi2":10}},"nearest_v1_detection_px":3}
    assert screen(r)
    r["photometry"]["strict"]["reduced_chi2"]=10.01
    assert not screen(r)
    sample={"obs_id":"ib2o01soq","target_name":"NGC-6819","dataRights":"PUBLIC","filters":"F606W","t_exptime":10,"t_min":55000,"t_max":55000.01}
    assert eligible(sample,CFG["programs"][0]) is None
    sample["t_exptime"]=600
    assert eligible(sample,CFG["programs"][0]) is not None
    header=fits.PrimaryHDU().header.tostring().encode("ascii")
    assert read_header(io.BytesIO(header+b"PIXELS"))==header
    primary=fits.PrimaryHDU()
    primary.header["PROPOSID"]=11688
    ext=fits.ImageHDU()
    ext.header["EXPNAME"]="ib2o01soj"
    assert member_extension(fits.HDUList([primary,ext]),"ib2o01soq","11688")[0]==1
    print("Short-exposure selection, primary header, telemetry member and prospective screen tests PASS",flush=True)


if __name__=="__main__":
    selftest()
    if sys.argv[1:]!=["--self-test"]:
        mode=sys.argv[1]
        args=list(map(pathlib.Path,sys.argv[2:]))
        {"--discover":discover,"--acquire":acquire,"--gaia":gaia,"--audit":audit}[mode](*args)
