# ASTRA architecture

This document is the **source of truth for module boundaries**. See [README.md](README.md) for running the project and [CONTRIBUTING.md](CONTRIBUTING.md) for development rules.

## Current runtime (not the future target)

```text
Android WebView / browser
  -> web UI (app/src/main/assets/)
  -> JavaScript astronomy runtime (astro/)
  -> local app state / storage (astra-public-v1)

Rust core (rust/astra-core/)
  -> pure geometry and compatibility calculations
  -> native tests and WebAssembly parity tests
  -> NOT connected to the production runtime yet
```

ASTRA currently distributes an Android WebView shell and a browser UI. The astronomical calculations used by the app are still performed in JavaScript. Migration to Rust is **incremental and test-first**; the presence of a Rust module does not mean the application uses it.

## Module ownership

| Path | Responsibility | Boundaries |
| --- | --- | --- |
| `astro/` | Active JavaScript astronomy engine, natal chart calculations, runtime adapters | No UI composition or user secrets. |
| `rust/astra-core/` | Pure typed Rust math, house geometry, aspects and experimental WASM ABI | No Android, WebView, network, persistent storage or UI dependencies. |
| `app/src/main/assets/` | Web UI, styles, presentation and application interaction | Preserve model/geometry precision and accessibility; do not duplicate astronomical formulas. |
| `app/src/main/java/` | Android platform shell and WebView integration | Keep platform and lifecycle code separate from astronomical math. |
| `scripts/` | Browser preview, bundle generation and deterministic developer checks | Avoid creating a second configuration authority. |
| `tests/` | Behavior, numerical parity, browser, responsive and visual regression | Synthetic fixtures; no real user data. |
| `ci/` | Preview signing fixture and CI-related assets | Test signature only; not production credentials. |
| `.github/workflows/` | Required automation, Android preview and Rust parity | Least privilege, traceability and controlled dependencies. |
| `docs/` | Focused design records, validation protocols and historical evidence | Current normative rules live in the owning root document. |

[local-state.js](app/src/main/assets/local-state.js) owns the `astra-public-v1` defaults, journal and event validation, local storage operations and JSON backup format. It runs before [app.js](app/src/main/assets/app.js), which supplies the local date, validators and label catalogs and resets transient UI state after import or deletion. The pre-CSS theme bootstrap still reads appearance preferences separately.

Android runtime packaging is owned by [app/runtime-assets.txt](app/runtime-assets.txt) and the [Android build](app/build.gradle.kts). Source CSS and browser-only assets remain available to development, but only the runtime manifest is staged into the APK. The [development guide](docs/development.md#android-preview) describes the byte-for-byte package gate.

## Engine dependency enforcement

The flat JavaScript engine modules in `astro/` may import other existing local `.mjs` modules using explicit `./` paths, and the approved external package `astronomy-engine`. Module dependency cycles are forbidden. This rule protects the engine from UI, platform, test and build-tool coupling.

[`tests/architecture-boundaries.test.mjs`](tests/architecture-boundaries.test.mjs) uses the existing esbuild resolver to examine every top-level engine module, including modules not reachable from the runtime entry point. It checks resolved import specifiers (including re-exports and literal dynamic imports), rejects imports outside the boundary, and reports cycles. Negative fixtures exercise the rule. The test runs with `npm test` in the Android preview workflow; it does not generate production assets.

This is not a full program analysis: computed runtime imports, global-object coupling, semantic duplication, and Rust or Android dependency graphs are outside this check's scope. Revisit the flat-module rule when introducing a deliberately nested engine layout.

## Compatibility invariants

- The persisted state format `astra-public-v1` must not break without an explicit, tested migration.
- Unknown birth time does not permit computing ASC, MC or houses. Host-local civil time resolution must handle IANA zones and daylight-saving transitions.
- Numerically validated geometry and longitudes must remain stable. Polar fallback must be explicitly identified as equal houses, never mislabeled Placidus.
- UI accessibility, keyboard navigation, the 320 px minimum viewport and strict historical visual baselines remain protected.
- Preview artifacts and signing are not proof of production readiness.

## Source of truth

- **User journeys and interface structure:** [UI_ARCHITECTURE.md](UI_ARCHITECTURE.md).
- **Visual identity and styling:** [DESIGN.md](DESIGN.md) and [CSS_ARCHITECTURE.md](CSS_ARCHITECTURE.md).
- **Rust type and numeric contracts:** [docs/rust-core-contract.md](docs/rust-core-contract.md).
- **Rust migration plan:** [docs/rust-first-roadmap.md](docs/rust-first-roadmap.md) (contains historical milestones; do not treat them as present status).
- **Setup and commands:** [Quick start](README.md#quick-start) and [development guide](docs/development.md).
- **Coding and review policy:** [CONTRIBUTING.md](CONTRIBUTING.md).
- **Agent handoff:** [AGENTS.md](AGENTS.md).

Do not duplicate the same normative rule in multiple files. Use links to the owning document. Any architecture change must update this document alongside the implementation.


### Inactive Android encrypted persistence adapter

The security work under #49 adds a platform-only `AndroidEncryptedStorage` backed by the testable `EncryptedStateVault`. It stores opaque snapshots in a credential-protected no-backup directory using Android Keystore and AES-GCM. The shared v1 state and backup contract remains owned by `local-state.js`; no second active writer or schema has been introduced. The staged NativeStorageChannel and local-state client are disabled until sole-writer migration acceptance; see the [transport gate](docs/android-security-audit.md#asynchronous-storage-transport--activation-gate). See the [security audit](docs/android-security-audit.md#encrypted-storage-implementation--inactive-platform-adapter) for activation and migration gates. The ordinary Preview and release still use localStorage; startup migration and sole-writer error handling are enabled only in the isolated opt-in storage test package until physical recovery checks are accepted.
