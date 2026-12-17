"""Discover and acquire fixed-star control exposures under the frozen v1 manifest.

No planetary data or candidate residuals are read. Preserve every selection
decision and product identity; never substitute an exposure after reduction.
"""
import hashlib
import importlib.util
import json
import pathlib
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT=pathlib.Path(__file__).resolve().parents[1]
MANIFEST=ROOT/"tests/fixtures/jpl-hst-fixed-control-v1.json"
API="https://mast.stsci.edu/api/v0.1/Download/file"
spec=importlib.util.spec_from_file_location("mast_metadata",ROOT/"scripts/acquire-jpl-observational-metadata.py")
mast=importlib.util.module_from_spec(spec);spec.loader.exec_module(mast)


def digest(raw):return hashlib.sha256(raw).hexdigest()


def write(path,data):mast.write_json(path,data)


def fetch_product(uri,path,size,cap):
    url=API+"?"+urllib.parse.urlencode({"uri":uri})
    h=hashlib.sha256();n=0
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"ASTRA-research/1.0"}),timeout=120) as r,path.open("wb") as f:
        while chunk:=r.read(1024*1024):
            n+=len(chunk)
            if n>cap:raise ValueError("product exceeds preregistered size ceiling")
            h.update(chunk);f.write(chunk)
    if n!=size:raise ValueError(f"catalogue size mismatch: {path.name}: {n} != {size}")
    return {"uri":uri,"url":url,"bytes":n,"sha256":h.hexdigest()}


def main():
    out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
    mode=sys.argv[2] if len(sys.argv)>2 else "--all"
    if mode not in ("--all","--discover-only","--retrieve"):raise ValueError("unknown acquisition mode")
    if mode=="--retrieve":
        retrieve(out);return
    metadata=out/"metadata";metadata.mkdir(exist_ok=True)
    m=json.loads(MANIFEST.read_bytes());sel=m["selection"]
    start=(datetime.fromisoformat(sel["date_start_utc"])-datetime(1858,11,17)).days
    end=(datetime.fromisoformat(sel["date_end_utc"])-datetime(1858,11,17)).days+1
    selected=[];ledger=[];products={}
    for p in m["programs"]:
        print(f"Discovering program {p['id']}",flush=True)
        rows=mast.query(metadata,"observations-"+p["id"],"Mast.Caom.Filtered",{"columns":"*","filters":[
            {"paramName":"obs_collection","values":["HST"]},
            {"paramName":"proposal_id","values":[p["id"]]},
            {"paramName":"instrument_name","values":[sel["instrument"]]}]})
        candidates=[]
        for r in rows:
            root=str(r.get("obs_id","")).lower()
            reason=None
            if not re.fullmatch(r"i[a-z0-9]{8}",root):reason="not individual exposure root"
            elif str(r.get("target_name","")).upper()!=p["target"]:reason="target mismatch"
            elif r.get("dataRights")!="PUBLIC":reason="not public"
            elif r.get("filters") not in sel["filters_priority"]:reason="filter not registered"
            elif r.get("t_min") is None or not start<=float(r["t_min"])<end:reason="outside date window"
            elif r.get("t_max") is None or float(r["t_max"])<=float(r["t_min"]):reason="invalid exposure interval"
            if reason:ledger.append({"program":p["id"],"root":root,"reason":reason});continue
            candidates.append(r)
        # Freeze all eligible roots before querying products. Dedupe archive
        # records by root deterministically, not by image residuals.
        candidates.sort(key=lambda r:(float(r["t_min"]),str(r["obs_id"]),str(r["obsid"])))
        candidates=list({str(r["obs_id"]).lower():r for r in reversed(candidates)}.values())
        ids=sorted({str(r["obsid"]) for r in candidates})
        print(f"Program {p['id']}: {len(rows)} metadata rows, {len(ids)} eligible roots",flush=True)
        for i in range(0,len(ids),20):
            print(f"Program {p['id']}: product batch {i//20+1}/{(len(ids)+19)//20}",flush=True)
            rows=mast.query(metadata,f"products-{p['id']}-{i//20:03d}","Mast.Caom.Products",{"obsid":",".join(ids[i:i+20])})
            for r in rows:
                if r.get("dataURI"):products[str(r["dataURI"])]=r
        visits={}
        for r in candidates:
            root=str(r["obs_id"]).lower();visit=root[:6]
            names=[root+"_flc.fits",root+"_spt.fits",root[:-1]+"j_jit.fits",root[:-1]+"j_jif.fits"]
            matched=[]
            for name in names:
                options=[(uri,v) for uri,v in products.items() if uri.lower().endswith("/"+name) and v.get("size") is not None and 0<int(v["size"])<=sel["max_bytes_per_product"]]
                if len(options)!=1:break
                uri,v=options[0];matched.append({"filename":name,"uri":uri,"size":int(v["size"])})
            if len(matched)!=4:
                ledger.append({"program":p["id"],"root":root,"reason":"missing/ambiguous/oversize required product"});continue
            visits.setdefault(visit,[]).append({"root":root,"visit":visit,"program":p["id"],"field":p["field"],"role":p["role"],"filter":r["filters"],"start_mjd_utc":float(r["t_min"]),"end_mjd_utc":float(r["t_max"]),"products":matched})
        groups=sorted(visits.values(),key=lambda g:(min(r["start_mjd_utc"] for r in g),g[0]["visit"]))
        for index,g in enumerate(groups):
            g.sort(key=lambda r:(sel["filters_priority"].index(r["filter"]),r["start_mjd_utc"],r["root"]))
            if index<p["max_visits"]:selected.append(g[0]);g=g[1:]
            for r in g:ledger.append({"program":p["id"],"root":r["root"],"reason":"not first eligible exposure in retained visit or visit budget"})
    write(out/"selection.json",{"manifest_sha256":digest(MANIFEST.read_bytes()),"selected":selected,"ledger":ledger,"source":"MAST","retrieved_utc":datetime.now(timezone.utc).isoformat()})
    if not selected or {r["role"] for r in selected}!={"calibration","holdout"}:raise ValueError("missing calibration or holdout exposure")
    if mode=="--discover-only":return
    retrieve(out)


def retrieve(out):
    selection=json.loads((out/"selection.json").read_bytes())
    if selection["manifest_sha256"]!=digest(MANIFEST.read_bytes()):raise ValueError("selection manifest mismatch")
    selected=selection["selected"]
    if not selected or {r["role"] for r in selected}!={"calibration","holdout"}:raise ValueError("missing calibration or holdout exposure")
    sel=json.loads(MANIFEST.read_bytes())["selection"]
    files=out/"fits";files.mkdir(exist_ok=True)
    results=[]
    for r in selected:
        for p in r["products"]:
            print(f"Retrieving {r['root']} {p['filename']} ({p['size']} bytes)",flush=True)
            try:record=fetch_product(p["uri"],files/p["filename"],p["size"],sel["max_bytes_per_product"]);record["status"]="retrieved"
            except Exception as e:record={"uri":p["uri"],"status":"error","error":str(e)}
            results.append({"root":r["root"],"filename":p["filename"],**record})
            write(out/"inventory.json",{"selection_sha256":digest((out/"selection.json").read_bytes()),"products":results,"admission":"not yet registered"})
    print(json.dumps({"selected":len(selected),"products":len(results),"retrieved":sum(r["status"]=="retrieved" for r in results)}))
    if any(r["status"]!="retrieved" for r in results):raise SystemExit("acquisition incomplete; evidence retained")


if __name__=="__main__":main()
