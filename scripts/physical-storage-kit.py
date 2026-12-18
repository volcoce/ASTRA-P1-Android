#!/usr/bin/env python3
"""Run only on an explicitly selected Galaxy A15, using a fresh synthetic package.
No backup settings, clear-data, uninstall, device-wide scans or ordinary Preview.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import time

TARGET="org.astra.publicapp.preview.storagetest"
TEST=TARGET+".test"
COMPONENT=TEST+"/org.astra.publicapp.StorageDeviceInstrumentation"

def ensure(condition,message):
    if not condition: raise SystemExit(message)
def process(args,check=True, timeout=60):
    return subprocess.run([str(x) for x in args],check=check,timeout=timeout,text=True,capture_output=True)
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def valid_report(text):
    lines=text.splitlines()
    return (lines.count("ASTRA_STORAGE_DEVICE_PASS")==1 and
            [x for x in lines if x.startswith("INSTRUMENTATION_CODE:")]==["INSTRUMENTATION_CODE: -1"] and
            not any("ASTRA_STORAGE_DEVICE_FAIL" in x or x.startswith(("INSTRUMENTATION_FAILED","INSTRUMENTATION_ABORTED")) for x in lines))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--serial",required=True)
    parser.add_argument("--sdk",required=True,type=Path)
    parser.add_argument("--kit",default=Path(__file__).parent,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--synthetic-only",action="store_true",required=True)
    opts=parser.parse_args()
    base=opts.kit.resolve()
    out=opts.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    adb=[str(opts.sdk/"platform-tools/adb"),"-s",opts.serial]
    def shell(*args,check=True, timeout=60):
        return process([*adb,"shell",*args],check=check,timeout=timeout).stdout.strip()
    def report(phase,name):
        text=shell("am","instrument","-w","-r","-e","storagePhase",phase,COMPONENT,timeout=120)
        (out/name).write_text(text+"\n")
        ensure(valid_report(text),"Instrumentation failed: "+name)
    analyzer=sorted(opts.sdk.glob("cmdline-tools/*/bin/apkanalyzer"))[-1]
    signer=sorted(opts.sdk.glob("build-tools/*/apksigner"))[-1]
    expected={}
    for line in (base/"SHA256SUMS").read_text().splitlines():
        sha,name=line.split()
        expected[name]=sha
    expected_cert=(base/"signer.sha256").read_text().strip()
    for name,pkg in (("app-debug.apk",TARGET),("app-debug-androidTest.apk",TEST)):
        apk=base/name
        ensure(digest(apk)==expected.get(name),"APK digest mismatch")
        ensure(process([analyzer,"manifest","application-id",apk]).stdout.strip()==pkg,"wrong APK identity")
        # Use the same signer/scheme policy as CI; never accept an APK solely
        # because one certificate digest appeared somewhere in the output.
        verification=process([sys.executable,base/"verify-apk-signature.py",
                              signer,apk,out/(name+".signature.json"),
                              "--expected-cert",expected_cert],check=False)
        ensure(verification.returncode==0,"invalid isolated APK certificate: "+name)
    ensure(process([*adb,"get-state"]).stdout.strip()=="device","explicit connected ADB device required")
    model=shell("getprop","ro.product.model")
    ensure(re.fullmatch(r"SM-A15[56][A-Z0-9/]*",model,re.I),"not a recognized Galaxy A15 model; stop")
    ensure(shell("getprop","ro.kernel.qemu")!="1","physical Galaxy required")
    for pkg in (TARGET,TEST):
        ensure(not shell("pm","path",pkg,check=False).startswith("package:"),"test package already installed; stop")
    (out/"device.txt").write_text(f"model={model}\napi={shell('getprop','ro.build.version.sdk')}\nandroid={shell('getprop','ro.build.version.release')}\ncommit={(base/'commit.txt').read_text().strip()}\n")
    for name in ("app-debug.apk","app-debug-androidTest.apk"):
        ensure("Success" in process([*adb,"install",base/name],timeout=120).stdout,"fresh install failed")
    print("Sur le Galaxy, n'ouvre QUE ASTRA Storage Test. Attends l'écran Redémarrage requis.",flush=True)
    with (out/"user-restart.interruption.txt").open("x") as stream:
        runner=subprocess.Popen([*adb,"shell","am","instrument","-w","-r","-e","storagePhase","user-restart",COMPONENT],stdout=stream,stderr=subprocess.STDOUT,text=True)
        try:
            end=time.monotonic()+45
            marker=""
            while time.monotonic()<end and runner.poll() is None:
                marker=shell("run-as",TARGET,"cat","files/crash-user-restart.ready",check=False)
                if re.fullmatch(r"user-restart:\d+",marker): break
                time.sleep(1)
            ensure(re.fullmatch(r"user-restart:\d+",marker) and marker.split(":")[1]==shell("pidof",TARGET),"no live checkpoint")
            (out/"user-restart.checkpoint").write_text(marker+"\n")
            old=marker.split(":")[1]
            print("Dans les 90 secondes: bouton Ouvrir les paramètres Android, puis Forcer l’arrêt, confirmer. NE PAS effacer les données. Ne relance pas encore.",flush=True)
            runner.wait(timeout=95)
            ensure(not shell("pidof",TARGET,check=False),"app not stopped")
            lines=(out/"user-restart.interruption.txt").read_text().splitlines()
            ensure("INSTRUMENTATION_CODE: 0" in lines and "INSTRUMENTATION_RESULT: shortMsg=Process crashed." in lines,"no interrupted instrumentation proof")
            input("Ouvre maintenant ASTRA Storage Test depuis son icône. Si le dialogue revient, répète l’arrêt. Quand Bienvenue dans ASTRA est visible, appuie sur Entrée ici.")
            new=shell("pidof",TARGET,check=False)
            ensure(re.fullmatch(r"\d+",new) and new!=old,"no independent launched process")
            (out/"user-restart.lifecycle.txt").write_text(f"previous_pid={old} new_pid={new} user_reported_ready=true\n")
            # Only after the user-reported READY and new PID: independently
            # verify durable native state in a fresh instrumentation process.
            print("Arrêt technique du seul paquet de test pour la vérification native indépendante.",flush=True)
            ensure(shell("pidof",TARGET,check=False)==new,"relaunched PID changed")
            shell("am","force-stop",TARGET)
            end=time.monotonic()+15
            while shell("pidof",TARGET,check=False) and time.monotonic()<end:
                time.sleep(.5)
            ensure(not shell("pidof",TARGET,check=False),"isolated app did not stop")
            with (out/"user-restart.lifecycle.txt").open("a") as f:
                f.write(f"verification_handoff_pid={new} stopped=true\n")
            report("verify-confirmed","user-restart.confirmed.txt")
            print("Redémarrage et état natif confirmés. Test isolé suivant: altération et perte de clé de la fixture uniquement.")
            input("Confirme que l'installation est toujours exclusivement synthétique en appuyant sur Entrée.")
            text=shell("am","instrument","-w","-r",COMPONENT,timeout=120)
            (out/"device-report.txt").write_text(text+"\n")
            ensure(valid_report(text),"isolated device tests failed")
            print("PASS: user restart and isolated Galaxy instrumentation. Backup and transfer remain NOT_TESTED.")
        finally:
            if runner.poll() is None:
                runner.terminate()
                runner.wait(timeout=10)
if __name__=="__main__": main()
