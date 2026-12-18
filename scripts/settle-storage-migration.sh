#!/usr/bin/env bash
# Independent restarts, only in the isolated synthetic test identity.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
: "${ANDROID_HOME:?}"
: "${ANDROID_SERIAL:?}"
test "$#" -eq 1
[[ "$1" =~ ^[a-z0-9-]+$ ]]
target=org.astra.publicapp.preview.storagetest
component="$target.test/org.astra.publicapp.StorageDeviceInstrumentation"
adb_bin="$ANDROID_HOME/platform-tools/adb"
out=app/build/storage-test/crash-reports
mkdir -p "$out"
stop_target() {
    "$adb_bin" -s "$ANDROID_SERIAL" shell am force-stop "$target"
    if "$adb_bin" -s "$ANDROID_SERIAL" shell pidof "$target" | grep -q '[0-9]'; then
        echo 'Target process did not stop' >&2
        exit 1
    fi
}
stop_target
for attempt in 1 2 3 4; do
    report="$out/$1.settle-$attempt.txt"
    test ! -e "$report"
    timeout 90 "$adb_bin" -s "$ANDROID_SERIAL" shell am instrument -w -r -e storagePhase settle-migration "$component" | tee "$report"
    python3 scripts/check-storage-device-report.py "$report"
    test "$(grep -Ec '^ASTRA_MIGRATION_(READY|PENDING)[[:space:]]*$' "$report")" -eq 1
    stop_target
    if grep -Eq '^ASTRA_MIGRATION_READY[[:space:]]*$' "$report"; then
        exit 0
    fi
done
echo 'Native migration did not confirm across independent process restarts' >&2
exit 1
