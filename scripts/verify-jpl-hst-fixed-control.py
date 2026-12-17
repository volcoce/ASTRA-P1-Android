"""Restore exact preselected HST controls and verify every product before replay."""
import hashlib
import json
import pathlib
import shutil
import sys
import zipfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def load(z,n):return json.loads(z.read(n))
def main():
    source,selection,dest,out=map(pathlib.Path,sys.argv[1:])
    out.mkdir(parents=True,exist_ok=True)
    dest.mkdir(parents=True,exist_ok=False)
    manifest=sha((ROOT/"tests/fixtures/jpl-hst-fixed-control-v1.json").read_bytes())
    with zipfile.ZipFile(source) as z, zipfile.ZipFile(selection) as s:
        if s.testzip():raise ValueError("selection CRC failure")
        frozen=load(s,"selection.json");raw=z.read("selection.json");selected=json.loads(raw)
        if frozen["manifest_sha256"]!=manifest or selected["manifest_sha256"]!=manifest:raise ValueError("manifest mismatch")
        if frozen["selected"]!=selected["selected"]:raise ValueError("frozen selections disagree")
        inv=load(z,"inventory.json")
        if inv["selection_sha256"]!=sha(raw):raise ValueError("source selection hash mismatch")
        expected={p["filename"]:(r["root"],p["uri"],p["size"]) for r in frozen["selected"] for p in r["products"]}
        records={p["filename"]:p for p in inv["products"]}
        if len(expected)!=28 or len(records)!=len(inv["products"]) or set(records)!=set(expected):raise ValueError("incomplete or duplicate inventory")
        if len(z.namelist())!=len(set(z.namelist())):raise ValueError("duplicate ZIP member")
        for info in z.infolist():
            rel=pathlib.PurePosixPath(info.filename)
            if rel.is_absolute() or ".." in rel.parts:raise ValueError("unsafe ZIP path")
            if info.is_dir():continue
            path=dest.joinpath(*rel.parts);path.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as inp,path.open("wb") as dst:shutil.copyfileobj(inp,dst,1024*1024)
        for name,(root,uri,size) in expected.items():
            r=records[name];path=dest/"fits"/name
            if r["status"]!="retrieved" or r["root"]!=root or r["uri"]!=uri or r["bytes"]!=size or path.stat().st_size!=size:raise ValueError("product provenance mismatch: "+name)
            with path.open("rb") as f:actual=hashlib.file_digest(f,"sha256").hexdigest()
            if actual!=r["sha256"]:raise ValueError("product hash mismatch: "+name)
        (out/"selection.json").write_bytes(raw)
        (out/"inventory.json").write_bytes(z.read("inventory.json"))
        report={"status":"VERIFIED","exposures":len(frozen["selected"]),"products":len(expected),"bytes":sum(p[2] for p in expected.values()),"manifest_sha256":manifest,"selection_sha256":sha(raw),"frozen_selection_sha256":sha(s.read("selection.json")),"inventory_sha256":sha(z.read("inventory.json"))}
        (out/"verification.json").write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report),flush=True)
if __name__=="__main__":main()
