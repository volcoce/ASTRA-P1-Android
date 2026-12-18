#!/usr/bin/env python3
"""Check actual AXML from an APK, not the source XML files."""
import hashlib
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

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
def verify(tool, apk):
    manifest=decoder(tool,"manifest","print",str(apk))
    app=manifest.find("application")
    if app is None or app.get(NS+"allowBackup")!="false" or app.get(NS+"fullBackupContent")!="@xml/backup_rules" or app.get(NS+"dataExtractionRules")!="@xml/data_extraction_rules":
        raise ValueError(f"{apk}: missing packaged backup denial")
    modern=decoder(tool,"resources","xml","--file","/res/xml/data_extraction_rules.xml",str(apk))
    legacy=decoder(tool,"resources","xml","--file","/res/xml/backup_rules.xml",str(apk))
    check_rules(modern,legacy)
    return {"package":manifest.get("package"),"sha256":hashlib.sha256(apk.read_bytes()).hexdigest(),"legacy_domains":len(DOMAINS),"cloud_domains":len(DOMAINS),"device_transfer_domains":len(DOMAINS),"status":"PASS_STATIC_ONLY"}
if __name__=="__main__":
    tool, report, *apks=sys.argv[1:]
    if len(apks)!=3: raise SystemExit("expected ordinary, unsigned release, isolated APK")
    results=[verify(tool,Path(x)) for x in apks]
    if {r["package"] for r in results}!={"org.astra.publicapp","org.astra.publicapp.preview","org.astra.publicapp.preview.storagetest"}:
        raise ValueError("unexpected app identities")
    Path(report).write_text(json.dumps(results,indent=2)+"\n")
    print("PASS: actual packaged legacy, cloud and D2D exclusions (static only)")
