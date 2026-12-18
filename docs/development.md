# Building and testing ASTRA

For the browser preview, follow the [quick start](../README.md#quick-start). Run commands from the repository root unless indicated otherwise.

## Common commands

| Command | Purpose |
| --- | --- |
| `npm ci` | Install dependencies from the lockfile. |
| `npm run dev` | Build the web assets and start the preview server. Restart after editing the astronomy engine. |
| `npm run bundle` | Rebuild the generated JavaScript and CSS assets. |
| `npm run lint:css` | Check CSS and source ownership. |
| `npm test` | Run the Node.js tests. |
| `npm run test:ui` | Run the five [browser suites](#browser-integration-tests). |
| `bash scripts/validate.sh standards` | Check shell syntax, documentation and repository conventions. |

## Reproduce current-version CI from a clean clone

[Android Preview](https://github.com/volcoce/Astra/actions/workflows/android.yml), [Rust Core Parity](https://github.com/volcoce/Astra/actions/workflows/rust-core.yml) and [Repository Standards](../.github/workflows/repository-standards.yml) share [scripts/validate.sh](../scripts/validate.sh).

Use Ubuntu 24.04 or an equivalent Linux environment with Bash and GNU utilities. On Windows, install the Linux toolchains inside Ubuntu on WSL.

- Install Git, Node.js 24.15 or later in the 24.x series, npm, Python 3.12 with venv and rustup.
- Install JDK 17, Gradle 9.3.1 and the Android SDK command-line tools. Set `JAVA_HOME` and `ANDROID_HOME`.

The script installs locked npm dependencies, browser tools, Rust 1.85.1 and Android SDK packages. The Android stage accepts SDK licenses automatically. Chromium system dependencies may require sudo. Omit `--with-deps` if they are already installed.

```bash
git clone https://github.com/volcoce/Astra.git
cd Astra
git rev-parse HEAD
python3.12 -m venv .venv
source .venv/bin/activate
bash scripts/validate.sh all --with-deps
```

Record the checkout SHA and tool versions. The script stops at the first failure. Only a complete run counts as a pass. GitHub Actions also verifies artifact transfers and enforces the final `debug` gate. The functional browser checks (including smoke screenshots followed by visual regression), responsive matrix and final screen matrix run on separate workers against the same SHA-256-verified bundles. The existing `web` check requires all three workers to succeed; `debug` still requires assets, web and Android. No stage is skipped based on changed paths.

List individual stages with `bash scripts/validate.sh --help`. Run `smoke` before `visual` to generate fresh screenshots and `android-build` before `android-evidence` to generate test reports.

The [historical B6 audit](css-b6-validation.md) compares immutable revisions. It requires separate evidence, as do [physical Android and TalkBack checks](p0-android-validation.md).

## Browser integration tests

Use synthetic fixtures. The `browser-install` stage installs `playwright==1.56.0`, `Pillow==11.3.0` and Playwright's Chromium build. Add `--with-deps` to that stage on a fresh Ubuntu host.

```bash
npm ci
npm run bundle
python3.12 -m venv .venv
source .venv/bin/activate
bash scripts/validate.sh browser-install
ASTRA_SCREENSHOT_DIR=tests/artifacts/screenshots npm run test:ui
python tests/visual-regression.py
```

## Rust core

The app uses JavaScript. The [experimental Rust core](rust-core-contract.md) runs separately for parity testing. Keep its WASM interface out of the app until integration has been reviewed.

With rustup installed, run the following stages to install Rust 1.85.1, rustfmt, Clippy and the `wasm32-unknown-unknown` target, then compare the compiled module with JavaScript.

```bash
npm ci
bash scripts/validate.sh rust-toolchain
cd rust
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo test --workspace --locked
cargo build --workspace --locked --release --target wasm32-unknown-unknown
cd ..
bash scripts/validate.sh rust-parity
```

The shared Rust parity stage also compares 1,025 native solar/lunar/phase samples with the locked JavaScript engine. Its release-mode timing probe reports scalar and grouped calculation times; timing is diagnostic, not an acceptance threshold or an Android benchmark.

## Android preview

Use the [Linux prerequisites](#reproduce-current-version-ci-from-a-clean-clone) above. The SDK stage installs platform 37.0 and build-tools 37.0.0, accepts SDK licenses and creates the `android-37` alias when needed.

```bash
npm ci
npm run bundle
bash scripts/validate.sh android-sdk
bash scripts/validate.sh signing
bash scripts/validate.sh android-build
bash scripts/validate.sh android-evidence
bash scripts/validate.sh android-release-security
bash scripts/validate.sh android-supply-chain
```

The build assembles `org.astra.publicapp.preview`, runs lint and JVM tests, then checks the XML results and APK runtime assets. The asset gate runs synthetic ZIP tests and requires the actual APK to contain exactly the files in [the Android runtime manifest](../app/runtime-assets.txt), with bytes identical to the built web inputs. Use the preview key only for local and CI tests. Never use it to sign a release.

### Release manifest security baseline

The Android job also runs the synthetic manifest regression suite and builds an unsigned release APK without production credentials. The SDK's `apkanalyzer manifest print` decodes the final packaged manifest (not just the source manifest). The gate checks the release package, backup and cleartext flags, data extraction rules reference, debug/test-only flags, requested and declared permissions, and exported components against the current minimal application boundary. New permissions or exported components require explicit review of this policy. The synthetic suite also checks the explicit exclusions in both backup rule sources. The report at `app/build/reports/security/release-manifest.json` includes the APK SHA-256, observed values and pass/fail/not tested results; CI retains it as `ASTRA-release-manifest-security`. The unsigned APK is not uploaded or distributed.

This is a static baseline for [#49](https://github.com/volcoce/Astra/issues/49), not a MASVS/MASTG assessment or signed release attestation. Backup domain coverage and actual device transfer, network behavior and redirects, WebView origin/frame isolation, imported data, production signing and the remaining applicable controls require separate evidence and remain untested here. Record their evidence, severity, remediation and retest during the full audit; never count a skipped check as a pass.

The [Android security audit record](android-security-audit.md) owns the outstanding device protocols and audit coverage. JVM tests exercise the styling message decision policy, Node tests exercise redirect rejection against a local test server, and Chromium tests exercise rejected imports. These are not Android instrumentation or transfer tests.

### Supply-chain and signer evidence

After the existing Android build and manifest stages, `bash scripts/validate.sh android-supply-chain` resolves the release runtime classpath and npm runtime lock, writes a CycloneDX 1.5 component inventory bound to the unsigned APK digest, and queries [OSV](https://google.github.io/osv.dev/api/) with only public package identifiers and versions. It also checks the debug preview's signature against the public fixture certificate. Reports are retained in `ASTRA-release-supply-chain`. A failed or incomplete query fails the stage; known matches are flagged for mandatory maintainer triage, not automatically treated as exploitable or accepted. No matches is not proof of vulnerability absence. This is a conservative resolved inventory, not bytecode/SBOM completeness proof; build/test, inactive Rust research, OS/WebView provider and exact artifact reachability need separate review.

Production signing is not performed by CI. For an explicitly authorized production-signed candidate, use the same SDK `apksigner` wrapper with the expected certificate SHA-256 obtained independently from the maintainer's release record and the forbidden preview certificate fingerprint. Never derive the expected fingerprint from the candidate itself. See [the audit procedure](android-security-audit.md#production-signature-verification). Do not upload a production key or change repository secrets.

Gradle synchronizes the manifest-listed assets into its generated build directory for all Android variants. The 16 CSS sources remain in the repository and browser development directory; Android receives only `astra.bundle.css`. The unlinked `manifest.webmanifest` is retained for browser consumers but is not part of the Android runtime. Preserve notices and icons. Re-run `npm run bundle` after source edits; do not edit the staged assets. Any new Android runtime asset requires updating the manifest.

To install an existing APK, see [Android preview](../README.md#android-preview). Before public distribution, review provenance, licenses, signing, accessibility and device evidence. The repository is private and has no declared open-source license.


### Encrypted storage adapter tests

The Android JVM test gate also exercises `EncryptedStateVaultTest`: authenticated encryption with synthetic bytes and injected write/read/cleanup/key failures. The platform adapter uses Android Keystore and AtomicFile but is not yet activated. JVM fixtures do not certify Android Keystore, filesystem crash recovery, backup exclusion or the live WebView migration. Follow the [security audit activation gate](android-security-audit.md#encrypted-storage-implementation--inactive-platform-adapter); never use real user data in these tests.

The staged transport adds `NativeStorageProtocolTest` to the Android JVM gate and native client tests to `tests/local-state.test.mjs` (run `node --test tests/local-state.test.mjs`). Actual WebView/Keystore integration is not certified by these tests; the live adapter remains disabled.

### Isolated encrypted-storage Android device tests

After the normal SDK, assets and signing setup, run `bash scripts/validate.sh android-storage-test-build` to compile the isolated debug and instrumentation APKs. Run `ANDROID_SERIAL=<disposable-device-serial> bash scripts/validate.sh android-storage-device` only on a fresh disposable emulator/device. The command refuses an existing test application and does not clear or uninstall any package. The separate package is not the normal Preview and must not be distributed as production. Keep `app/build/storage-test/device-report.txt` and the tested revision/device/WebView details as evidence. CI compiles these tests but does not execute them on Android. See [startup migration gate](android-security-audit.md#startup-migration-and-disposable-device-instrumentation).

The Android CI job now also runs `bash scripts/validate.sh android-storage-emulator` on a fresh GitHub-hosted Android 35 KVM emulator; it retains `ASTRA-encrypted-storage-device` evidence. This stage requires the hosted CI environment and cannot target a connected physical phone. Local `android-storage-device` still requires an explicitly selected fresh test device. Until the run succeeds, Android execution remains unverified.

The first emulator run on `a0d9388` failed before instrumentation because `adb` was absent from PATH despite the SDK installation. The validation script now checks and uses the SDK's explicit `platform-tools/adb` executable; a passing device report is still mandatory.

The storage device stage invokes `am instrument -w -r` and validates both the unique success marker and the exact Android final result code via `scripts/check-storage-device-report.py`. Its synthetic report fixtures run when compiling the isolated test package.

The hosted emulator stage additionally invokes `scripts/check-storage-process-death.sh` after a successful ordinary instrumented run. This CI-only harness requires the dedicated AVD and serial, resets only the synthetic isolated package, verifies five live-PID checkpoints before force-stop, and requires a separate successful recovery report. It must not be used on a personal device. Evidence is retained in `ASTRA-encrypted-storage-device/crash-reports/`.


The CI-only process-death harness retains its original five stops and then runs six independent cases on the verified AVD: actual incomplete first native write, actual native commit before read-back, actual WebView read-back, verified ownership marker, legacy cleanup, and intact-ciphertext Keystore deletion. The host checks a synced live-PID marker, explicit interrupted instrumentation code and a separate successful recovery report for each case. The new isolated debug source set is selected only by `astraEncryptedStorageTest=true`; normal debug/release use a no-op probe. The only modified JavaScript is an in-memory response for the explicitly armed isolated test phase, not a packaged or checked-in asset. The first-write case validates explicit preservation/export, not automatic reset; lost-key recovery validates fail-closed behavior, not decryption. Keep all evidence in the existing device artifact; physical-device and backup/D2D evidence remain separate gates.

The build also checks DEX marker presence only in the isolated APK and absence from the ordinary Preview and unsigned release; all three must package an uninstrumented local-state.js.

For key loss, the synthetic migration seed completes in a separate process, which is stopped before key deletion. Read-only WebView probes must confirm durable legacy cleanup and ownership before the deletion; the final restart uses separate recovery UI and marker assertions, and any timeout logs only boolean state diagnostics.

The host now executes baseline and each independent new scenario in a separate fail-fast shell and records one PASS/FAIL per group in case-results.txt. A failed baseline does not suppress independent coverage; every group must pass for CI success. The original no-resurrection assertion remains strict. The new synthetic observations are limited to absent/identical/different legacy data and ownership-marker presence, not plaintext. #1077 demonstrated a cleanup durability gap; do not activate encryption from a later green run alone.

The eighth independent group creates a fresh native-only synthetic vault without seeding WebView plaintext or the ownership marker, deletes the actual intact-vault key, and checks restart recovery UI. It does not replace the strict migrated key-loss scenario; both must pass. #1078 reproduced identical stale legacy bytes and absent ownership marker after interruption and after seed setup. Encryption remains disabled.

The ninth storage group tests reappearance of the exact old synthetic legacy JSON after a newer real UI save. Version 2 of the inactive authenticated vault stores the original digest and native pending/confirmed migration state atomically alongside the current snapshot; a new app process must observe absence before confirmation, and native writes fail closed while pending. The trusted v2 bridge must open ready before writes. The WebView marker is not a durability signal. The isolated test stage now seeds the fixture and invokes `scripts/settle-storage-migration.sh` (bounded fresh-process attempts, strict reports, isolated package only) before normal tests; the process-death harness verifies the original boundaries and a separately confirmed restart after each committed migration. The exact payload must survive metadata transitions; a confirmed open must leave ciphertext unchanged. No confirmation is inferred from a delay or same-process read-back. The aggregate requires nine passing groups. The Android emulator results for this candidate are pending, and migration/activation of ordinary Preview or release remains prohibited.
