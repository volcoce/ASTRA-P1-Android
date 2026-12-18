#!/usr/bin/env bash
# Shared current-version validation commands for a fresh checkout and CI.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."

usage() {
  cat <<'HELP'
Usage: bash scripts/validate.sh [all|stage] [--with-deps]
  all                       Run all current-version gates (default)
  standards                 Repository policy and shell syntax
  dependencies              Install locked npm dependencies
  assets                    Build and verify both web bundles
  lint-css                  CSS lint and ownership
  engine                    Node tests, syntax, preset-data exclusion
  browser-install           Install pinned Python/browser dependencies
  smoke, referential, catalog, responsive, matrix, visual
                            Individual browser/visual gates
  rust-toolchain, rust-format, rust-lint, rust-tests, rust-wasm, rust-parity
                            Rust toolchain and individual validation gates
  android-sdk, signing, android-build, android-evidence
                            Android SDK, preview key, build/lint/test, XML and APK asset gates
  android-release-security  Build an unsigned release APK and check its manifest
  android-supply-chain      Inventory release dependencies, query advisories, verify preview signature
  android-storage-test-build  Compile isolated device APK and instrumentation
  android-cloud-test-build  Compile isolated AndroidJUnitRunner cloud test APKs
  android-storage-device      Run instrumentation on an explicit disposable ANDROID_SERIAL
  android-storage-emulator    Run instrumentation on a fresh CI Android 35 emulator
  --with-deps               Install Chromium OS dependencies (Ubuntu; only
                            for all or browser-install)
Historical B6 and physical device validation are separate protocols.
HELP
}

stage="${1:-all}"
if (( $# > 0 )); then shift; fi
if [[ "$stage" == "--help" || "$stage" == "-h" ]]; then usage; exit 0; fi
browser_flags=()
if (( $# > 0 )); then
  if [[ ( "$stage" == all || "$stage" == browser-install ) && $# == 1 && "$1" == --with-deps ]]; then
    browser_flags+=(--with-deps)
  else
    usage >&2
    exit 2
  fi
fi

printf '\n== ASTRA validation: %s ==\n' "$stage"
case "$stage" in
  all)
    git rev-parse HEAD
    git status --short
    for part in standards dependencies assets lint-css engine; do
      bash scripts/validate.sh "$part"
    done
    bash scripts/validate.sh browser-install "${browser_flags[@]}"
    for part in smoke referential catalog responsive matrix visual \
      rust-toolchain rust-format rust-lint rust-tests rust-wasm rust-parity \
      android-sdk signing android-build android-evidence android-release-security android-supply-chain; do
      bash scripts/validate.sh "$part"
    done
    ;;
  standards)
    bash -n scripts/validate.sh
    node scripts/check-repository-standards.mjs
    ;;
  dependencies)
    npm ci --no-audit --no-fund
    ;;
  assets)
    npm run bundle
    test -s app/src/main/assets/runtime.bundle.js
    test -s app/src/main/assets/astra.bundle.css
    ;;
  lint-css)
    npm run lint:css
    ;;
  engine)
    npm test
    node --check app/src/main/assets/app.js
    grep_status=0
    grep -R -E 'ASTRA_FORECASTS|p1-data.js|data.js.gz|PRESET=' app/src/main/assets astro || grep_status=$?
    if [[ "$grep_status" == 0 ]]; then
      echo 'Preview assets must not contain historical precomputed data.' >&2
      exit 1
    elif [[ "$grep_status" != 1 ]]; then
      exit "$grep_status"
    fi
    ;;
  browser-install)
    python -m pip install playwright==1.56.0 Pillow==11.3.0
    python -m playwright install "${browser_flags[@]}" chromium
    ;;
  smoke)
    ASTRA_SCREENSHOT_DIR="${ASTRA_SCREENSHOT_DIR:-tests/artifacts/screenshots}" python tests/ui-smoke.py
    ;;
  referential)
    python tests/ui-referential.py
    ;;
  catalog)
    python tests/ui-catalog.py
    ;;
  responsive)
    python tests/ui-responsive.py
    ;;
  matrix)
    python tests/ui-final-matrix.py
    ;;
  visual)
    python tests/visual-regression.py
    ;;
  rust-toolchain)
    cd rust
    rustup toolchain install 1.85.1 --profile minimal --component rustfmt --component clippy --target wasm32-unknown-unknown
    ;;
  rust-format)
    cd rust
    cargo fmt --all -- --check
    ;;
  rust-lint)
    cd rust
    cargo clippy --workspace --all-targets --locked -- -D warnings
    cargo clippy --workspace --all-targets --all-features --locked -- -D warnings
    cargo clippy --workspace --lib --all-features --target wasm32-unknown-unknown --locked -- -D warnings
    ;;
  rust-tests)
    cd rust
    cargo test --workspace --locked -- --show-output
    cargo test --workspace --all-features --locked -- --show-output
    ;;
  rust-wasm)
    cd rust
    cargo build --workspace --locked --release --target wasm32-unknown-unknown
    ;;
  rust-parity)
    node --test tests/rust-parity.mjs tests/ephemeris-native-parity.mjs
    ;;
  android-sdk)
    : "${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK directory}"
    sdkmanager="$(find "$ANDROID_HOME/cmdline-tools" -type f -path '*/bin/sdkmanager' | sort -V | tail -n 1)"
    test -n "$sdkmanager"
    # Ignore yes(1)'s SIGPIPE, not sdkmanager's exit status.
    (set +o pipefail; yes | "$sdkmanager" --licenses > /dev/null)
    "$sdkmanager" --install "platforms;android-37.0" "build-tools;37.0.0"
    if [[ -d "$ANDROID_HOME/platforms/android-37.0" && ! -e "$ANDROID_HOME/platforms/android-37" ]]; then
      ln -s "$ANDROID_HOME/platforms/android-37.0" "$ANDROID_HOME/platforms/android-37"
    fi
    ;;
  signing)
    # This is the repository's public preview/test key, never a production key.
    base64 --decode ci/astra-preview-test-signing.p12.b64 > ci/astra-preview-test-signing.p12
    test -s ci/astra-preview-test-signing.p12
    keytool -list -storetype PKCS12 -keystore ci/astra-preview-test-signing.p12 -storepass 'astra-preview-TEST-only-2026' >/dev/null
    ;;
  android-build)
    gradle --no-daemon :app:assembleDebug :app:lintDebug :app:testDebugUnitTest
    ;;
  android-evidence)
    python3 scripts/check-android-test-results.py app/build/test-results/testDebugUnitTest
    python3 tests/test_apk_assets.py
    python3 scripts/check-apk-assets.py app/build/outputs/apk/debug/app-debug.apk \
      app/runtime-assets.txt app/src/main/assets
    python3 scripts/check-storage-probe-packaging.py app/build/outputs/apk/debug/app-debug.apk
    ;;
  android-release-security)
    : "${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK directory}"
    python3 tests/test_release_manifest.py
    apkanalyzer="$(find "$ANDROID_HOME/cmdline-tools" -type f -path '*/bin/apkanalyzer' | sort -V | tail -n 1)"
    test -x "$apkanalyzer"
    # Always inspect an unsigned artifact; production signing is a separate gate.
    env -u ASTRA_RELEASE_KEYSTORE gradle --no-daemon :app:assembleRelease
    python3 scripts/check-release-manifest.py "$apkanalyzer" \
      app/build/outputs/apk/release/app-release-unsigned.apk \
      app/build/reports/security/release-manifest.json
    python3 scripts/check-storage-probe-packaging.py app/build/outputs/apk/release/app-release-unsigned.apk
    ;;
  android-storage-test-build)
    python3 tests/test_storage_device_report.py
    python3 tests/test_storage_user_restart.py
    gradle --no-daemon -PastraEncryptedStorageTest=true :app:assembleDebug :app:assembleDebugAndroidTest
    python3 scripts/check-storage-probe-packaging.py app/build/storage-test/outputs/apk/debug/app-debug.apk --isolated
    ;;
  android-cloud-test-build)
    python3 tests/test_physical_device_catalog.py
    : "${ANDROID_HOME:?Android SDK required}"
    gradle --no-daemon -PastraEncryptedStorageTest=true -PastraCloudDeviceTest=true :app:assembleDebug :app:assembleDebugAndroidTest
    apk=app/build/cloud-test/outputs/apk/debug/app-debug.apk
    testapk=app/build/cloud-test/outputs/apk/androidTest/debug/app-debug-androidTest.apk
    test -s "$apk" && test -s "$testapk"
    python3 scripts/check-storage-probe-packaging.py "$apk" --isolated
    analyzer="$(find "$ANDROID_HOME/cmdline-tools" -type f -path '*/bin/apkanalyzer' | sort -V | tail -n 1)"
    test "$("$analyzer" manifest application-id "$apk")" = org.astra.publicapp.preview.storagetest
    test "$("$analyzer" manifest application-id "$testapk")" = org.astra.publicapp.preview.storagetest.test
    "$analyzer" manifest print "$testapk" | grep -q 'androidx.test.runner.AndroidJUnitRunner'
    cert="$(keytool -exportcert -storetype PKCS12 -keystore ci/astra-preview-test-signing.p12 -storepass astra-preview-TEST-only-2026 -alias astra_preview | sha256sum | cut -d' ' -f1)"
    for f in "$apk" "$testapk"; do
        python3 scripts/verify-apk-signature.py "$ANDROID_HOME/build-tools/37.0.0/apksigner" "$f" "$f.signature.json" --expected-cert "$cert" >/dev/null
    done
    echo "PASS: cloud JUnit fixture APKs, isolated identity, runner and signer"
    ;;
  android-storage-emulator)
    : "${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK directory}"
    test "${GITHUB_ACTIONS:-}" = true
    test -c /dev/kvm
    sudo chmod 0666 /dev/kvm
    sdkmanager="$(find "$ANDROID_HOME/cmdline-tools" -type f -path '*/bin/sdkmanager' | sort -V | tail -n 1)"
    avdmanager="$(dirname "$sdkmanager")/avdmanager"
    image="system-images;android-35;google_apis;x86_64"
    "$sdkmanager" --install "platform-tools" "emulator" "$image"
    # SDK installation does not guarantee platform-tools is on the runner PATH.
    adb_bin="$ANDROID_HOME/platform-tools/adb"
    test -x "$adb_bin"
    export PATH="$ANDROID_HOME/platform-tools:$PATH"
    "$adb_bin" version
    "$adb_bin" start-server
    export ANDROID_AVD_HOME="$RUNNER_TEMP/astra-storage-avd"
    mkdir -p "$ANDROID_AVD_HOME" app/build/storage-test
    printf "no\n" | "$avdmanager" create avd --name astra-storage-ci --package "$image"
    export ANDROID_SERIAL=emulator-5556
    if "$adb_bin" devices | grep -q "^${ANDROID_SERIAL}[[:space:]]"; then exit 1; fi
    "$ANDROID_HOME/emulator/emulator" -avd astra-storage-ci -port 5556 -no-window -no-audio -no-snapshot -wipe-data -no-boot-anim -gpu swiftshader -accel on >app/build/storage-test/emulator.log 2>&1 &
    emulator_pid=$!
    trap '"$adb_bin" -s "$ANDROID_SERIAL" emu kill >/dev/null 2>&1 || true; kill "$emulator_pid" 2>/dev/null || true' EXIT
    timeout 240 "$adb_bin" -s "$ANDROID_SERIAL" wait-for-device
    ready=0
    for attempt in $(seq 1 120); do
      if [[ "$("$adb_bin" -s "$ANDROID_SERIAL" shell getprop sys.boot_completed | tr -d '\r')" == 1 ]]; then ready=1; break; fi
      sleep 2
    done
    test "$ready" = 1
    "$adb_bin" -s "$ANDROID_SERIAL" shell wm dismiss-keyguard
    "$adb_bin" -s "$ANDROID_SERIAL" shell getprop ro.build.fingerprint > app/build/storage-test/device-info.txt
    "$adb_bin" -s "$ANDROID_SERIAL" shell dumpsys webviewupdate >> app/build/storage-test/device-info.txt
    timeout 360 bash scripts/validate.sh android-storage-device
    timeout 900 bash scripts/check-storage-process-death.sh
    # Run backup first so a UI/instrumentation timeout cannot contaminate its
    # fresh fixture. Both remain independently mandatory and the UX probe resets.
    backup_status=0
    timeout 360 bash scripts/check-storage-local-backup.sh || backup_status=$?
    ux_status=0
    timeout 240 python3 scripts/check-storage-user-restart.py || ux_status=$?
    test "$((ux_status + backup_status))" = 0
    ;;
  android-storage-device)
    : "${ANDROID_SERIAL:?Select an explicit disposable Android device}"
    : "${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK directory}"
    adb_bin="$ANDROID_HOME/platform-tools/adb"
    test -x "$adb_bin"
    "$adb_bin" -s "$ANDROID_SERIAL" get-state
    bash scripts/validate.sh android-storage-test-build
    target=org.astra.publicapp.preview.storagetest
    if "$adb_bin" -s "$ANDROID_SERIAL" shell pm path "$target" | grep -q '^package:'; then
      echo 'Storage test package already installed; use a fresh disposable instance.' >&2
      exit 1
    fi
    : "${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK directory}"
    apkanalyzer="$(find "$ANDROID_HOME/cmdline-tools" -type f -path '*/bin/apkanalyzer' | sort -V | tail -n 1)"
    app_apk=app/build/storage-test/outputs/apk/debug/app-debug.apk
    test_apk=app/build/storage-test/outputs/apk/androidTest/debug/app-debug-androidTest.apk
    test "$("$apkanalyzer" manifest application-id "$app_apk")" = "$target"
    test "$("$apkanalyzer" manifest application-id "$test_apk")" = "$target.test"
    if "$adb_bin" -s "$ANDROID_SERIAL" shell pm path "$target.test" | grep -q '^package:'; then
      echo 'Instrumentation already installed; use a fresh disposable instance.' >&2
      exit 1
    fi
    "$adb_bin" -s "$ANDROID_SERIAL" install "$app_apk"
    "$adb_bin" -s "$ANDROID_SERIAL" install "$test_apk"
    mkdir -p app/build/storage-test/crash-reports
    seed_report=app/build/storage-test/crash-reports/device.seed.txt
    "$adb_bin" -s "$ANDROID_SERIAL" shell am instrument -w -r -e storagePhase key-loss-seed "$target.test/org.astra.publicapp.StorageDeviceInstrumentation" | tee "$seed_report"
    python3 scripts/check-storage-device-report.py "$seed_report"
    bash scripts/settle-storage-migration.sh device
    report=app/build/storage-test/device-report.txt
    # Raw output exposes the Activity result code hidden by the default stream reporter.
    "$adb_bin" -s "$ANDROID_SERIAL" shell am instrument -w -r "$target.test/org.astra.publicapp.StorageDeviceInstrumentation" | tee "$report"
    python3 scripts/check-storage-device-report.py "$report"
    ;;
  android-supply-chain)
    : "${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK directory}"
    python3 tests/test_release_supply_chain.py
    gradle --no-daemon :app:exportReleaseDependencies
    python3 scripts/release-dependency-audit.py package-lock.json \
      app/build/reports/security/maven-release.tsv \
      app/build/outputs/apk/release/app-release-unsigned.apk app/build/reports/security
    preview_cert="$(keytool -exportcert -storetype PKCS12 \
      -keystore ci/astra-preview-test-signing.p12 -storepass 'astra-preview-TEST-only-2026' \
      -alias astra_preview | sha256sum | cut -d' ' -f1)"
    python3 scripts/verify-apk-signature.py "$ANDROID_HOME/build-tools/37.0.0/apksigner" \
      app/build/outputs/apk/debug/app-debug.apk app/build/reports/security/preview-signature.json \
      --expected-cert "$preview_cert"
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
printf 'PASS: %s\n' "$stage"
