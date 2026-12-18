#!/usr/bin/env bash
# Package the exact tested isolated APKs, never ordinary Preview/release.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
: "${ANDROID_HOME:?}"
out=app/build/storage-test/physical-kit
apk=app/build/storage-test/outputs/apk/debug/app-debug.apk
testapk=app/build/storage-test/outputs/apk/androidTest/debug/app-debug-androidTest.apk
apkanalyzer="$(find "$ANDROID_HOME/cmdline-tools" -type f -path '*/bin/apkanalyzer' | sort -V | tail -n 1)"
apksigner="$ANDROID_HOME/build-tools/37.0.0/apksigner"
test "$("$apkanalyzer" manifest application-id "$apk")" = org.astra.publicapp.preview.storagetest
test "$("$apkanalyzer" manifest application-id "$testapk")" = org.astra.publicapp.preview.storagetest.test
python3 scripts/check-storage-device-report.py app/build/storage-test/device-report.txt
python3 scripts/check-storage-device-report.py app/build/storage-test/crash-reports/user-restart.confirmed.txt
cert="$(keytool -exportcert -storetype PKCS12 -keystore ci/astra-preview-test-signing.p12 -storepass astra-preview-TEST-only-2026 -alias astra_preview | sha256sum | cut -d' ' -f1)"
# Reuse the scheme-aware verifier (Build-Tools 37 prints V3.0 Signer,
# not the historical Signer #1 prefix). Verify both isolated APKs, fail closed.
test ! -e "$out"
mkdir -p "$out"
for p in "$apk" "$testapk"; do
    python3 scripts/verify-apk-signature.py "$apksigner" "$p" \
        "$out/$(basename "$p").signature.json" --expected-cert "$cert"
done
cp "$apk" "$out/app-debug.apk"
cp "$testapk" "$out/app-debug-androidTest.apk"
cp scripts/physical-storage-kit.py "$out/"
cp scripts/verify-apk-signature.py "$out/"
cp docs/android-physical-test-kit.md "$out/README.md"
printf '%s\n' "$cert" > "$out/signer.sha256"
git rev-parse HEAD > "$out/commit.txt"
printf '%s\n' "${PR_HEAD_SHA:-$(git rev-parse HEAD)}" > "$out/head-commit.txt"
(cd "$out" && sha256sum app-debug.apk app-debug-androidTest.apk > SHA256SUMS)
