#!/usr/bin/env python3
"""CI-only: press the actual pending UI action, force stop in Settings, re-launch."""
import os
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

TARGET = "org.astra.publicapp.preview.storagetest"
COMPONENT = TARGET + ".test/org.astra.publicapp.StorageDeviceInstrumentation"
OUT = Path("app/build/storage-test/crash-reports")
ADB = [str(Path(os.environ["ANDROID_HOME"]) / "platform-tools/adb"), "-s", os.environ["ANDROID_SERIAL"]]

def adb(*args, check=True, timeout=30):
    r = subprocess.run([*ADB, *args], text=True, capture_output=True, timeout=timeout)
    if check and r.returncode:
        raise RuntimeError(f"ADB failed: {args[0]} {r.stderr.strip()}")
    return r.stdout.strip()

def ensure(condition, message):
    if not condition:
        raise RuntimeError(message)

def nodes():
    # Dedicated CI emulator only, never inspect a personal screen.
    adb("shell", "uiautomator", "dump", "/data/local/tmp/astra-restart-ui.xml")
    xml = adb("shell", "cat", "/data/local/tmp/astra-restart-ui.xml")
    return list(ET.fromstring(xml).iter("node"))

def match(node, label):
    return any(node.get(k, "").strip().casefold() == label.casefold() for k in ("text", "content-desc"))

def wait_for(predicate, seconds=35, *, stage="restart UI"):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            result = predicate(nodes())
            # ElementTree leaf nodes are false in a boolean context. Match
            # only None as absent; an enabled leaf button is a real result.
            if result is not None:
                print(f"UI observed: {stage}", flush=True)
                return result
        except (ET.ParseError, RuntimeError, subprocess.TimeoutExpired):
            pass
        time.sleep(1)
    raise RuntimeError(f"expected {stage} not found")

def tap(node):
    bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
    ensure(bounds, "no safe bounds")
    x1, y1, x2, y2 = map(int, bounds.groups())
    ensure(x2 > x1 and y2 > y1, "empty bounds")
    adb("shell", "input", "tap", str((x1+x2)//2), str((y1+y2)//2))

def labeled(elements, label, package):
    return next((n for n in elements if n.get("package")==package and match(n,label)
                 and n.get("enabled")=="true"), None)

def startup_state(elements):
    if labeled(elements,"Ouvrir les paramètres Android",TARGET) is not None:
        return "pending"
    if any(n.get("package")==TARGET and match(n,"Bienvenue dans ASTRA") for n in elements):
        return "ready"
    return None

def pid():
    return adb("shell", "pidof", TARGET, check=False)

def stop_isolated(expected_pid=None):
    if expected_pid is not None:
        ensure(pid()==expected_pid, "relaunched process no longer matches the observed PID")
    adb("shell","am","force-stop",TARGET)
    end=time.monotonic()+15
    while pid() and time.monotonic()<end:
        time.sleep(.5)
    ensure(not pid(), "isolated process still running")


def selected_logcat(text):
    # Synthetic disposable emulator. Keep system process/ANR/instrumentation
    # diagnostics only; never publish an unfiltered logcat.
    system_tags = re.compile(r"ActivityManager|ActivityTaskManager|AndroidRuntime|am_proc_start|am_proc_died|am_instrument|ANR|ActivityThread|Zygote|WebViewFactory", re.I)
    relevant = re.compile(re.escape(TARGET) + r"|storagetest\.test|instrumentation|ANR|FATAL EXCEPTION|Process .* died|am_proc_", re.I)
    secret = re.compile(r"authorization|bearer[ =]|password|api[_-]?key|token[ =]", re.I)
    lines = [line[:700] for line in text.splitlines()
             if (TARGET in line or (system_tags.search(line) and relevant.search(line)))
             and not secret.search(line)]
    return "\n".join(lines[-350:])

def timeout_diagnostics():
    # Capture diagnostic evidence before the finally block stops this sandboxed
    # process. All commands are bounded and failure to collect is explicit.
    def probe(name, args, timeout=8):
        try:
            result = subprocess.run([*ADB, *args], capture_output=True, text=True, timeout=timeout)
            output = result.stdout.strip()
            if name == "system-logcat":
                output = selected_logcat(output)
            elif name == "android-processes":
                output = "\n".join(l for l in output.splitlines() if TARGET in l or "storagetest.test" in l)
            elif name == "process-list":
                output = "\n".join(l for l in output.splitlines() if TARGET in l or "storagetest.test" in l)
            elif name == "java-threads":
                output = "\n".join(output.splitlines()[:700])
            return f"[{name}] status={result.returncode}\n{output or '(no matching output)'}\n{result.stderr[:1000]}"
        except (subprocess.TimeoutExpired, OSError) as exc:
            return f"[{name}] collection unavailable: {type(exc).__name__}"
    parts = [
        probe("native-breadcrumbs", ("shell","run-as", TARGET,"cat","files/verify-confirmed.trace")),
        probe("process-list", ("shell","ps","-A","-o","PID,PPID,STAT,NAME")),
        probe("system-logcat", ("shell","logcat","-d","-b","main","-b","system","-b","events","-v","threadtime","-t","2500"), timeout=15),
        probe("android-processes", ("shell","dumpsys","activity","processes"), timeout=10)
    ]
    current = pid()
    if re.fullmatch(r"\\d+", current):
        parts.append(probe("java-threads", ("shell","debuggerd","-j",current),timeout=10))
    else:
        parts.append("[java-threads] unavailable: no isolated process PID")
    (OUT/"user-restart.system.txt").write_text("\n\n".join(parts)+"\n")

def verify_durable_ready(current):
    # The user-like restart and READY screen are already observed. Stop that
    # exact process before instrumentation instead of asking AMS to attach to
    # a live UI process. No clear-data, and verify-confirmed checks READY before
    # starting its Activity; the additional stop cannot create the READY bit.
    stop_isolated(current)
    with (OUT/"user-restart.lifecycle.txt").open("a") as f:
        f.write(f"verification_handoff_pid={current} stopped=true\n")
    confirmed=OUT/"user-restart.confirmed.txt"
    try:
        result=adb("shell","am","instrument","-w","-r","-e","storagePhase","verify-confirmed",COMPONENT,timeout=90)
    except subprocess.TimeoutExpired as error:
        partial=error.stdout or b""
        if isinstance(partial,bytes): partial=partial.decode("utf-8",errors="replace")
        confirmed.write_text(partial+"\nHOST_TIMEOUT: verify-confirmed\n")
        timeout_diagnostics()
        raise
    confirmed.write_text(result+"\n")
    subprocess.run(["python3","scripts/check-storage-device-report.py",str(confirmed)],check=True)

def force_stop_from_ui():
    tap(wait_for(lambda es: labeled(es,"Ouvrir les paramètres Android",TARGET), stage="pending settings button"))
    def app_details(es):
        own_app = any(n.get("package")=="com.android.settings" and match(n,"ASTRA Storage Test") for n in es)
        if own_app:
            return labeled(es,"Force stop","com.android.settings")
        return None
    tap(wait_for(app_details, stage="isolated app-info Force stop button"))
    # Only the confirmation dialog in Settings. Do not select any storage action.
    tap(wait_for(lambda es: labeled(es,"OK","com.android.settings"), stage="system Force stop confirmation"))
    end=time.monotonic()+15
    while pid() and time.monotonic()<end:
        time.sleep(.5)
    ensure(not pid(), "UI force-stop did not terminate target")

def run():
    ensure(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ["ANDROID_SERIAL"]=="emulator-5556","CI only")
    ensure(adb("shell","getprop","ro.kernel.qemu")=="1","emulator required")
    ensure(adb("emu","avd","name").splitlines()[0]=="astra-storage-ci","wrong AVD")
    OUT.mkdir(parents=True,exist_ok=True)
    subprocess.run(["python3","scripts/check-storage-device-report.py","app/build/storage-test/device-report.txt"],check=True)
    stop_isolated()
    ensure(adb("shell","pm","clear",TARGET)=="Success","synthetic reset failed")
    report=OUT/"user-restart.interruption.txt"
    with report.open("x") as stream:
        process=subprocess.Popen([*ADB,"shell","am","instrument","-w","-r","-e","storagePhase","user-restart",COMPONENT],stdout=stream,stderr=subprocess.STDOUT,text=True)
        try:
            marker=""
            end=time.monotonic()+50
            while time.monotonic()<end and process.poll() is None:
                marker=adb("shell","run-as",TARGET,"cat","files/crash-user-restart.ready",check=False)
                if re.fullmatch(r"user-restart:\d+",marker):
                    break
                time.sleep(1)
            ensure(re.fullmatch(r"user-restart:\d+",marker) and marker.split(":")[1]==pid(),"live pending checkpoint missing")
            (OUT/"user-restart.checkpoint").write_text(marker+"\n")
            old=pid()
            force_stop_from_ui()
            process.wait(timeout=20)
            lines=report.read_text().splitlines()
            ensure("INSTRUMENTATION_RESULT: shortMsg=Process crashed." in lines and "INSTRUMENTATION_CODE: 0" in lines,"missing real stop report")
            ensure(not any("ASTRA_STORAGE_DEVICE_PASS" in l or "ASTRA_STORAGE_DEVICE_FAIL" in l for l in lines),"unexpected completed run")
            for attempt in range(1,5):
                adb("shell","am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER","-n",TARGET+"/org.astra.publicapp.MainActivity")
                current=pid()
                ensure(current and current!=old,"launcher did not create a new process")
                status=wait_for(startup_state, stage="relaunch pending or ready UI")
                with (OUT/"user-restart.lifecycle.txt").open("a") as f:
                    f.write(f"attempt={attempt} previous_pid={old} new_pid={current} UI={status}\n")
                if status=="ready":
                    break
                # If localStorage resurrected, the same actual user path is repeated.
                old=current
                force_stop_from_ui()
            else:
                raise RuntimeError("migration never ready after genuine user restarts")
            verify_durable_ready(current)
            print("PASS: user restart via Android app info, actual process death, launcher and native confirmation")
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
            stop_isolated()

if __name__=="__main__":
    run()
