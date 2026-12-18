#!/usr/bin/env python3
"""Check actual AXML from an APK, not the source XML files."""
import hashlib
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

DOMAINS={"root","file","database","sharedpref","external","device_root","device_file","device_database","device_sharedpref"}
NS="{http://schemas.android.com/apk/res/android}"
def check_section(section):
    if len(section)!=len(DOMAINS) or any(x.tag!="exclude" or x.get("path")!="." or set(x.attrib)!={"domain","path"} or len(x) for x in section) or {x.get("domain") for x in section}!=DOMAINS:
        raise ValueError(f"{section.tag}: exclusions do not cover precisely all intended domains")
def check_rules(modern, legacy):
    if modern.tag!="data-extraction-rules" or [x.tag for x in modern]!=["cloud-backup","device-transfer"] or legacy.tag!="full-backup-content":
        raise ValueError("unexpected backup XML schema")
    for section in [legacy,*modern]:
        check_section(section)
def decoder(tool, *args):
    return ET.fromstring(subprocess.check_output([tool,*args],text=True))
def resolve_reference(reference, name, table):
    """Match the manifest's compiled resource ID to the exact XML entry.
    A named reference is accepted only if the corresponding table entry exists.
    No alternative configuration or unexpected file may be silently ignored.
    """
    pattern=r"^\s*resource\s+(0x[0-9a-fA-F]+)\s+(?:[\w.]+:)?xml/([\w.]+)\s*$"
    entries=list(re.finditer(pattern,table,re.MULTILINE))
    matches=[m for m in entries if m.group(2)==name]
    if len(matches)!=1:
        raise ValueError(f"missing/ambiguous compiled xml/{name}")
    entry=matches[0]
    if reference not in ("@xml/"+name,"@ref/"+entry.group(1).lower(),"@"+entry.group(1).lower()):
        raise ValueError(f"wrong reference {reference!r} for xml/{name} ({entry.group(1)})")
    # Limit the block to this resource, including when a different type follows.
    tail=table[entry.end():]
    block=re.split(r"^\s*(?:resource\s+0x[0-9a-fA-F]+|type\s+|Package\s+)",tail,maxsplit=1,flags=re.MULTILINE)[0]
    files=re.findall(r"\bres/[A-Za-z0-9_./-]+\.xml\b",block)
    # AAPT2 can shorten the packaged filename (e.g. res/4j.xml).
    # Resource ID and entry identity, not the source filename, bind the file.
    if len(files)!=1 or any(part in (".","..") for part in PurePosixPath(files[0]).parts):
        raise ValueError(f"unexpected compiled file configurations for xml/{name}: {files}")
    return "/"+files[0]

def verify(tool, aapt2, apk):
    manifest=decoder(tool,"manifest","print",str(apk))
    app=manifest.find("application")
    if app is None or app.get(NS+"allowBackup")!="false":
        raise ValueError(f"{apk}: missing packaged backup denial")
    table=subprocess.check_output([aapt2,"dump","resources",str(apk)],text=True)
    modern_path=resolve_reference(app.get(NS+"dataExtractionRules"),"data_extraction_rules",table)
    legacy_path=resolve_reference(app.get(NS+"fullBackupContent"),"backup_rules",table)
    modern=decoder(tool,"resources","xml","--file",modern_path,str(apk))
    legacy=decoder(tool,"resources","xml","--file",legacy_path,str(apk))
    check_rules(modern,legacy)
    return {"package":manifest.get("package"),"sha256":hashlib.sha256(apk.read_bytes()).hexdigest(),"legacy_domains":len(DOMAINS),"cloud_domains":len(DOMAINS),"device_transfer_domains":len(DOMAINS),"status":"PASS_STATIC_ONLY"}
if __name__=="__main__":
    tool, aapt2, report, *apks=sys.argv[1:]
    if len(apks)!=3: raise SystemExit("expected ordinary, unsigned release, isolated APK")
    results=[verify(tool,aapt2,Path(x)) for x in apks]
    if {r["package"] for r in results}!={"org.astra.publicapp","org.astra.publicapp.preview","org.astra.publicapp.preview.storagetest"}:
        raise ValueError("unexpected app identities")
    Path(report).write_text(json.dumps(results,indent=2)+"\n")
    print("PASS: actual packaged legacy, cloud and D2D exclusions (static only)")
