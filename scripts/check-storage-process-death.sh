#!/usr/bin/env bash
# Run only after the normal isolated instrumentation passed on the fresh CI emulator.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
: "${ANDROID_HOME:?}"
test "${GITHUB_ACTIONS:-}" = true
test "${ANDROID_SERIAL:-}" = emulator-5556
adb_bin="$ANDROID_HOME/platform-tools/adb"
test -x "$adb_bin"
target=org.astra.publicapp.preview.storagetest
component="$target.test/org.astra.publicapp.StorageDeviceInstrumentation"
out=app/build/storage-test/crash-reports
mkdir -p "$out"
adb_device() { "$adb_bin" -s "$ANDROID_SERIAL" "$@"; }
test "$(adb_device shell getprop ro.kernel.qemu | tr -d '\r')" = 1
test "$(adb_device emu avd name | head -n 1 | tr -d '\r')" = astra-storage-ci
# The normal suite deliberately corrupts its own synthetic vault. Reset only
# that just-tested package on this dedicated CI emulator, never a phone.
python3 scripts/check-storage-device-report.py app/build/storage-test/device-report.txt
reset_fixture() {
    local label="$1"
    adb_device shell am force-stop "$target"
    adb_device shell pm clear "$target" | tee "$out/$label.reset.txt"
    grep -qx 'Success' "$out/$label.reset.txt"
}
interrupt_at() {
    local phase="$1" ledger="$2" command_pid marker pid status attempt
    echo "CHECKPOINT $phase"
    if adb_device shell pidof "$target" | grep -q '[0-9]'; then
        echo 'Unexpected existing target process' >&2
        exit 1
    fi
    timeout 110 "$adb_bin" -s "$ANDROID_SERIAL" shell am instrument -w -r -e storagePhase "$phase" "$component" >"$out/$phase.txt" 2>&1 &
    command_pid=$!
    marker=
    for attempt in $(seq 1 80); do
        if ! kill -0 "$command_pid" 2>/dev/null; then break; fi
        marker="$(adb_device shell run-as "$target" cat "files/crash-$phase.ready" 2>/dev/null | tr -d '\r' || true)"
        if [[ "$marker" =~ ^$phase:[0-9]+$ ]]; then break; fi
        sleep 1
    done
    if ! [[ "$marker" =~ ^$phase:[0-9]+$ ]]; then
        cat "$out/$phase.txt"
        echo 'Checkpoint missing; refusing to count an interruption' >&2
        exit 1
    fi
    pid="${marker##*:}"
    test "$(adb_device shell pidof "$target" | tr -d '\r')" = "$pid"
    kill -0 "$command_pid"
    echo "$marker" | tee "$out/$phase.checkpoint"
    adb_device shell am force-stop "$target"
    if adb_device shell pidof "$target" | grep -q '[0-9]'; then
        echo 'Target process did not stop' >&2
        exit 1
    fi
    # Interrupted instrumentation is deliberately not a successful test run.
    # Require the verified checkpoint and process termination instead.
    set +e
    wait "$command_pid"
    status=$?
    set -e
    cat "$out/$phase.txt"
    test "$status" -ne 124
    if grep -Eq 'ASTRA_STORAGE_DEVICE_(PASS|FAIL)|^INSTRUMENTATION_CODE: -1[[:space:]]*$' "$out/$phase.txt"; then
        echo 'Unexpected completed instrumentation at interruption point' >&2
        exit 1
    fi
    # A real killed instrumentation must report the observed crash and code 0.
    grep -qx 'INSTRUMENTATION_RESULT: shortMsg=Process crashed\.' "$out/$phase.txt"
    grep -qx 'INSTRUMENTATION_CODE: 0' "$out/$phase.txt"
    printf '%s pid=%s host_exit=%s stopped=true\n' "$phase" "$pid" "$status" | tee -a "$out/$ledger"
}
recover_phase() {
    local phase="$1" report="$2"
    timeout 90 "$adb_bin" -s "$ANDROID_SERIAL" shell am instrument -w -r -e storagePhase "$phase" "$component" | tee "$out/$report"
    python3 scripts/check-storage-device-report.py "$out/$report"
}
# Fail if stale results could be mistaken for this execution.
test ! -e "$out/checkpoints.txt"
test ! -e "$out/boundary-checkpoints.txt"
reset_fixture baseline
for phase in before-migration after-commit after-cleanup during-write after-save; do
    interrupt_at "$phase" checkpoints.txt
done
recover_phase recover recovery.txt
test "$(wc -l < "$out/checkpoints.txt")" -eq 5
echo 'PASS: five forced process stops and authenticated recovery'

# Independent migrations at real native and WebView boundaries, plus intact
# ciphertext with a deliberately deleted real Keystore key. Reset only this
# CI-only disposable package between cases to avoid state overlap.
for phase in boundary-first-write boundary-native-commit boundary-readback boundary-marker boundary-cleanup key-loss; do
    reset_fixture "$phase"
    if [[ "$phase" == key-loss ]]; then
        recover_phase key-loss-seed key-loss.seed.txt
        adb_device shell am force-stop "$target"
    fi
    interrupt_at "$phase" boundary-checkpoints.txt
    recover_phase "recover-$phase" "$phase.recovery.txt"
    echo "PASS: $phase independent recovery verification"
done
test "$(wc -l < "$out/boundary-checkpoints.txt")" -eq 6
echo 'PASS: five actual migration boundaries and intact-ciphertext key-loss checks'
