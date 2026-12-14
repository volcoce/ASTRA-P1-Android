# ASTRA

ASTRA is a private, experimental, offline-first astrology application for Android and the browser. The interface is currently in French. Astronomical computations run on the device; no user account is required.

[Android CI](https://github.com/volcoce/Astra/actions/workflows/android.yml) · [Rust CI](https://github.com/volcoce/Astra/actions/workflows/rust-core.yml) · [Engineering standards](CONTRIBUTING.md) · [Architecture](ARCHITECTURE.md)

## Product

- **Today:** daily sky, lunar phases, sign changes and events.
- **Calendar:** monthly views and personal events.
- **Birth chart:** dynamic natal chart, planets, house systems, aspects and date comparisons.
- **Settings:** birth profile, tropical/sidereal zodiac and appearance.
- **Journal:** personal notes stored locally, alongside profile data and preferences.

The saved data format is `astra-public-v1`. Sidereal calculations use an approximate Lahiri ayanamsa. If the birth time is unknown, the application must not invent an ascendant or houses. Astrology interpretations are symbolic; astronomical precision and uncertainty must be represented accurately.

## Quick start

Requirements: Node.js **24.15+ (Node 24 series)**, npm and a modern browser.

```bash
git clone https://github.com/volcoce/Astra.git
cd Astra
npm ci
npm run dev
```

Open http://127.0.0.1:4173/. Bundles are generated on startup; restart after changing astronomy engine sources.

## Common commands

| Command | Purpose |
| --- | --- |
| `npm ci` | Install exactly the locked npm dependencies. |
| `npm run dev` | Run the local browser preview. |
| `npm run bundle` | Build JavaScript and CSS assets. |
| `npm run lint:css` | Validate CSS and source ownership. |
| `npm test` | Run Node.js tests. |
| `npm run test:ui` | Run browser integration tests (Python/Playwright required). |
| `node scripts/check-repository-standards.mjs` | Validate onboarding documents and repository conventions. |

### Reproduce current-version CI from a clean clone

The shared [validation script](scripts/validate.sh) is the source of truth for the commands used by Android Preview, Rust core parity and Repository standards. Use Ubuntu 24.04 (or an equivalent Linux environment) with Bash and GNU utilities. On Windows, use an Ubuntu WSL environment with the Linux toolchains installed there. Install Git, Node.js 24.15+ (24 series), Python 3.12 with venv, rustup, JDK 17, Gradle 9.3.1 and Android command-line tools; set `JAVA_HOME` and `ANDROID_HOME` appropriately. The script installs locked npm dependencies, the pinned Python/browser packages, Rust 1.85.1 and its components, and the Android 37.0 platform/build-tools. SDK installation accepts the SDK licenses; Chromium OS dependency installation may require sudo.

```bash
git clone https://github.com/volcoce/Astra.git
cd Astra
git rev-parse HEAD
python3.12 -m venv .venv
source .venv/bin/activate
bash scripts/validate.sh all --with-deps
```

Record the checkout SHA and tool versions in your reproduction report. For an already provisioned Linux host, omit `--with-deps`. The script stops at the first failing command; no partial run counts as a full pass. It builds assets once, runs repository checks, CSS/Node tests and the preset-data exclusion, all five browser suites and visual regression, Rust format/lint/tests/WASM parity, and the Android SDK setup, test signing, build, lint and unit-test XML evidence check. The Android SDK stage creates the `android-37` alias for the installed `android-37.0` platform when necessary. Use a fresh clone for auditable results rather than relying on previous build outputs.

Run `bash scripts/validate.sh --help` for individual stages. For example, `bash scripts/validate.sh visual` requires fresh screenshots from the smoke stage, and `bash scripts/validate.sh android-evidence` requires XML reports from the Android build. CI calls the same stages while keeping separate jobs, artifact integrity verification and the final `debug` gate.

The historical [B6 audit](docs/css-b6-validation.md) remains a separate immutable-reference protocol, not part of current-version build validation. Physical Android/TalkBack and manual B6 dispositions require separate evidence and cannot be inferred from this script.

### Browser integration tests

The browser suite uses Python **3.12**, Playwright **1.56.0**, Pillow **11.3.0** and the Playwright-managed Chromium build, matching Android Preview CI. Install the pinned tools in an isolated environment before invoking `npm run test:ui`:

```bash
npm ci
npm run bundle
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install playwright==1.56.0 Pillow==11.3.0
python -m playwright install chromium
ASTRA_SCREENSHOT_DIR=tests/artifacts/screenshots npm run test:ui
python tests/visual-regression.py
```

On Ubuntu runners, install browser system packages using `python -m playwright install --with-deps chromium`, as in CI. On Windows, activate the virtual environment with its platform-specific script. Run the tests on synthetic fixtures only. This suite is browser-based and does not replace physical Android/TalkBack or the separate historical B6 audit.

### Rust core

The Rust core contains pure geometry and compatibility calculations. **It is not the active application engine yet.** The current JavaScript runtime remains authoritative for production behavior.

Requirements: Rust **1.85.1** with `rustfmt`, `clippy` and the `wasm32-unknown-unknown` target.

```bash
cd rust
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo test --workspace --locked
cargo build --workspace --locked --release --target wasm32-unknown-unknown
cd ..
node --test tests/rust-parity.mjs
```

The parity tests compare compiled Rust/WASM with the legacy JavaScript engine. The compatibility ABI is experimental and must not be used by the app without a reviewed integration plan.

## Android preview

Additional requirements: JDK **17**, Gradle **9.3.1**, Android SDK **37** and build-tools **37.0.0**. Build the web assets before building Android.

```bash
npm ci
npm run bundle
bash scripts/validate.sh android-sdk
bash scripts/validate.sh signing
gradle --no-daemon :app:assembleDebug :app:lintDebug :app:testDebugUnitTest
python3 scripts/check-android-test-results.py app/build/test-results/testDebugUnitTest
```

The signing file is **for local and CI test builds only**. Never reuse the preview signing material for production. The preview package ID is `org.astra.publicapp.preview`.

To download an existing preview APK, open the [Android workflow](https://github.com/volcoce/Astra/actions/workflows/android.yml), select a successful run on `main`, and download the `ASTRA-PREVIEW-debug-Android17-stable-signature` artifact. Back up local application data before uninstalling.

## Repository navigation

| Entry point | Source of truth |
| --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Components, boundaries and ownership. |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Engineering standards and change workflow. |
| [Maintenance inventory](docs/maintenance-inventory.md) | Evidence for UI cleanup, dependency usage and follow-up reviews. |
| [AGENTS.md](AGENTS.md) | Self-contained operational instructions for coding agents. |
| [UI_ARCHITECTURE.md](UI_ARCHITECTURE.md) | UX structure, accessibility and navigation. |
| [DESIGN.md](DESIGN.md) | Visual design requirements. |
| [docs/rust-core-contract.md](docs/rust-core-contract.md) | Typed Rust core contract and numeric constraints. |
| [CHANGELOG.md](CHANGELOG.md) | Version history, maintained at release time. |
| [SECURITY.md](SECURITY.md) | Vulnerability reporting and security boundaries. |

## Data, dependencies and distribution

Data stays on the device unless explicitly exported. JSON backups may contain sensitive personal data. City lookup uses Open-Meteo Geocoding; no account or cloud synchronization is implemented. Generated CSS and JavaScript bundles are not tracked in Git.

The repository is private and has no declared open-source license. Preview builds are not production releases. Validate release provenance, legal dependencies, signing keys, accessibility and physical-device behavior before any public distribution.
