#!/usr/bin/env bash
# Platform transport experiment on disposable CI AVD only. No account or cloud.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
test "${GITHUB_ACTIONS:-}" = true
test "${ANDROID_SERIAL:-}" = emulator-5556
: "${ANDROID_HOME:?}"
adb_bin="$ANDROID_HOME/platform-tools/adb"
adb_device() { "$adb_bin" -s "$ANDROID_SERIAL" "$@"; }
test "$(adb_device shell getprop ro.kernel.qemu | tr -d '\r')" = 1
test "$(adb_device emu avd name | head -n 1 | tr -d '\r')" = astra-storage-ci
target=org.astra.publicapp.preview.storagetest
component="$target.test/org.astra.publicapp.StorageDeviceInstrumentation"
control=org.astra.publicapp.preview.backupcontrol
out=app/build/storage-test/backup-reports
mkdir -p "$out"
status="$out/result.txt"
test ! -e "$status"
app_apk=app/build/storage-test/outputs/apk/debug/app-debug.apk
test_apk=app/build/storage-test/outputs/apk/androidTest/debug/app-debug-androidTest.apk
# The AVD is owned exclusively by this job. Never switch backup settings on a phone.
adb_device shell bmgr list transports | tee "$out/transports.txt"
transport="$(sed -En 's/^[[:space:]*]*(android\/com\.android\.internal\.backup\.LocalTransport|com\.android\.localtransport\/\.LocalTransport)[[:space:]]*$/\1/p' "$out/transports.txt" | head -n 1)"
if [[ -z "$transport" ]]; then
    echo 'NOT_TESTED: no allowlisted local backup transport' | tee "$status"
    exit 0
fi
# Positive control: an isolated no-code, backup-enabled app with exactly one
# synthetic file. If it cannot round trip, absence in ASTRA proves nothing.
tools="$ANDROID_HOME/build-tools/37.0.0"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cat >"$work/AndroidManifest.xml" <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.astra.publicapp.preview.backupcontrol" android:versionCode="1">
 <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35"/>
 <application android:label="ASTRA Backup Positive Control" android:debuggable="true" android:allowBackup="true">
  <activity android:name=".ControlActivity" android:exported="true"/>
 </application>
</manifest>
XML
"$tools/aapt2" link -I "$ANDROID_HOME/platforms/android-37/android.jar" --manifest "$work/AndroidManifest.xml" -o "$work/control-unsigned.apk"
mkdir -p "$work/classes" "$work/dex"
cat >"$work/ControlActivity.java" <<'JAVA'
package org.astra.publicapp.preview.backupcontrol;
public final class ControlActivity extends android.app.Activity {
    @Override public void onCreate(android.os.Bundle b) { super.onCreate(b); finish(); }
}
JAVA
javac -source 8 -target 8 -classpath "$ANDROID_HOME/platforms/android-37/android.jar" -d "$work/classes" "$work/ControlActivity.java"
"$tools/d8" --min-api 26 --lib "$ANDROID_HOME/platforms/android-37/android.jar" --output "$work/dex" "$work/classes/org/astra/publicapp/preview/backupcontrol/ControlActivity.class"
(cd "$work/dex" && zip -q "$work/control-unsigned.apk" classes.dex)
"$tools/zipalign" -f 4 "$work/control-unsigned.apk" "$work/control-aligned.apk"
"$tools/apksigner" sign --ks ci/astra-preview-test-signing.p12 --ks-pass pass:astra-preview-TEST-only-2026 --ks-key-alias astra_preview --key-pass pass:astra-preview-TEST-only-2026 --out "$work/control.apk" "$work/control-aligned.apk"
test -z "$(adb_device shell pm path "$control" 2>/dev/null || true)"
adb_device shell bmgr enable true | tee "$out/enable.txt"
adb_device shell bmgr transport "$transport" | tee "$out/selected.txt"
adb_device shell bmgr list transports | tee "$out/selected-list.txt"
# Refuse to call backupnow unless the selected transport is the local one.
grep -F "* $transport" "$out/selected-list.txt"
adb_device shell bmgr init "$transport" | tee "$out/init.txt"
adb_device install "$work/control.apk" | tee "$out/control.install.txt"
adb_device shell am start -W -n "$control/.ControlActivity" | tee "$out/control.launch.txt"
adb_device shell "run-as $control sh -c 'mkdir -p files; printf ASTRA-SYNTHETIC-CONTROL > files/sentinel.txt'"
test "$(adb_device shell run-as "$control" cat files/sentinel.txt)" = ASTRA-SYNTHETIC-CONTROL
adb_device shell bmgr backupnow "$control" | tee "$out/control.backup.txt"
if ! grep -F "Package $control with result: Success" "$out/control.backup.txt"; then
    echo 'NOT_TESTED: local transport positive control backup did not succeed' | tee "$status"
    exit 0
fi
adb_device shell bmgr list sets | tee "$out/restore-sets.txt"
mapfile -t tokens < <(sed -En 's/^[[:space:]]*([0-9a-fA-F]+)[[:space:]]*:.*$/\1/p' "$out/restore-sets.txt")
if [[ "${#tokens[@]}" -ne 1 ]]; then
    echo 'NOT_TESTED: no unique local restore set' | tee "$status"
    exit 0
fi
adb_device uninstall "$control" | tee "$out/control.uninstall.txt"
adb_device install "$work/control.apk" | tee "$out/control.reinstall.txt"
adb_device shell bmgr restore "${tokens[0]}" "$control" | tee "$out/control.restore.txt"
for _ in $(seq 1 15); do
    if [[ "$(adb_device shell run-as "$control" cat files/sentinel.txt 2>/dev/null || true)" = ASTRA-SYNTHETIC-CONTROL ]]; then break; fi
    sleep 1
done
if [[ "$(adb_device shell run-as "$control" cat files/sentinel.txt 2>/dev/null || true)" != ASTRA-SYNTHETIC-CONTROL ]]; then
    echo 'NOT_TESTED: positive control sentinel did not restore' | tee "$status"
    exit 0
fi
echo 'PASS: positive-control sentinel restored' | tee "$out/control.result.txt"
# Only now attempt the same local platform flow for a confirmed synthetic vault.
adb_device shell am force-stop "$target"
adb_device shell pm clear "$target" | tee "$out/target.reset.txt"
grep -qx Success "$out/target.reset.txt"
adb_device shell am instrument -w -r -e storagePhase backup-seed "$component" | tee "$out/target.seed.txt"
python3 scripts/check-storage-device-report.py "$out/target.seed.txt"
bash scripts/settle-storage-migration.sh backup-probe
adb_device shell am instrument -w -r -e storagePhase verify-confirmed "$component" | tee "$out/target.confirmed.txt"
python3 scripts/check-storage-device-report.py "$out/target.confirmed.txt"
adb_device shell run-as "$target" cat files/astra-backup-synthetic.txt | grep -qx ASTRA-BACKUP-SYNTHETIC
adb_device shell bmgr backupnow "$target" | tee "$out/target.backup.txt"
# Explicit refusal is expected. Success can be safe only if restore confirms no data.
if grep -Fi "Package $target with result: Backup is not allowed" "$out/target.backup.txt"; then
    outcome=REFUSED
elif grep -F "Package $target with result: Success" "$out/target.backup.txt"; then
    outcome=BACKUP_REPORTED_SUCCESS
else
    echo 'NOT_TESTED: unrecognized target backup result' | tee "$status"
    exit 0
fi
adb_device uninstall "$target" | tee "$out/target.uninstall.txt"
adb_device install "$app_apk" | tee "$out/target.reinstall.txt"
# The instrumentation APK may remain installed; do not install over other identities.
if ! adb_device shell pm path "$target.test" | grep -q '^package:'; then
    adb_device install "$test_apk" | tee "$out/target.test-reinstall.txt"
fi
adb_device shell bmgr restore "${tokens[0]}" "$target" | tee "$out/target.restore.txt"
adb_device shell am instrument -w -r -e storagePhase backup-empty "$component" | tee "$out/target.empty.txt"
python3 scripts/check-storage-device-report.py "$out/target.empty.txt"
echo "PASS_LOCAL_ONLY: positive control restored; target=$outcome; no marker, legacy, vault, key or synthetic file restored" | tee "$status"
