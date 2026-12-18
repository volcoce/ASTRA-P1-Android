# Contributing to ASTRA

This document defines the **permanent engineering standard** for ASTRA. The repository must be understandable by an engineer or coding agent without prior conversations, private context or knowledge of historical milestone codes.

## Five principles

1. **Clarity:** every module, function, file, workflow and comment has one identifiable purpose and a descriptive name.
2. **Consistency:** technical names, code comments, commit messages and normative documentation are in English. Product-facing French strings are localization, not a violation.
3. **Maintainability:** make small, testable, reversible changes; avoid mixing refactors with functional fixes.
4. **Reusability:** prefer shared primitives and validated interfaces over duplicated implementations.
5. **Reproducibility:** pin toolchains and dependencies, use lockfiles, deterministic inputs and recorded CI artifacts.

Prefer KISS, DRY and YAGNI; apply SOLID only where it reduces actual coupling. Simplicity is a quality requirement, alongside stability, security and numerical accuracy.

## Start here

Read [README.md](README.md) to install and run the project and [ARCHITECTURE.md](ARCHITECTURE.md) to locate the owning module. For changes to UX, consult [UI_ARCHITECTURE.md](UI_ARCHITECTURE.md) and [DESIGN.md](DESIGN.md). For Rust types and numerical bounds, consult [docs/rust-core-contract.md](docs/rust-core-contract.md).

Do not create a new abstraction, dependency, configuration source or framework without a documented need. Prefer extending a well-owned module to creating a second competing implementation.

## Project management

Follow the [project management policy](docs/project-management.md) for issue scope, ownership, work selection, native Projects, milestones and delivery traceability. Use the repository issue forms and PR template; preserve the distinction between an implementation PR and completion of an umbrella issue.

## Branches, commits and review

- Develop from the current `main` on a short-lived, narrowly scoped branch (trunk-based development). Do not commit directly to `main`.
- Use **Conventional Commits**, for example `fix(geometry): handle polar fallback`, `test(core): cover boundary angles`, `docs(repo): clarify setup`.
- Use **Semantic Versioning** for released versions. A preview or internal build is not implicitly a production release.
- Keep a pull request focused. Describe the problem, modified contracts, commands and tests run, evidence, limitations and rollback strategy when applicable.
- Obtain passing relevant checks before merging. Never alter assertions, baseline images, quality gates or numerical tolerances merely to make CI green.

## Code and configuration

- Name modules and functions by purpose, not by old project stage labels.
- Keep platform dependencies outside pure astronomical/domain calculations.
- Avoid hard-coded values without a named constant and a documented rationale.
- Lock dependency versions and toolchains. Explain additions and removals in the PR. Commit npm dependency changes together with `package-lock.json`. CI uses `npm ci` and must fail if the lockfile is missing or inconsistent with the manifest.
- Use the existing configuration owner rather than creating duplicate config files.
- Keep secrets out of tracked data, tests and logs. Test-only signing material must never be treated as a production secret.
- Remove abandoned files, duplicated documentation and obsolete comments only after checking references and supported behavior.

## Validation

Run checks appropriate to the edited area, and use CI as the canonical complete validation. The shared [validation entry point](scripts/validate.sh) owns the current-version commands; follow the [development guide](docs/development.md#reproduce-current-version-ci-from-a-clean-clone) for a clean-clone reproduction. Individual commands below are useful for targeted development:

| Scope | Command or workflow |
| --- | --- |
| Repository conventions | `node scripts/check-repository-standards.mjs` |
| Node logic | `npm test` |
| CSS | `npm run lint:css` |
| JS bundle | `npm run bundle` |
| Rust formatting | `cd rust && cargo fmt --all -- --check` |
| Rust lint | `bash scripts/validate.sh rust-lint` (default and all features, native targets and WASM library) |
| Rust tests | `cd rust && cargo test --workspace --locked` |
| WASM parity | Build WASM, then `node --test tests/rust-parity.mjs` |
| Android and browser | [Android CI](https://github.com/volcoce/Astra/actions/workflows/android.yml) |

Preserve accessibility, keyboard use, responsive layouts (including 320 px), reduced motion and current mobile UX. For strict visual comparisons that are in scope, **do not introduce pixel tolerances, masks or silent fixture rewrites**.

During the planned UI redesign, new current-version pixel-perfect before/after comparison requirements are temporarily suspended by the owner (2026-12-15, [#23](https://github.com/volcoce/Astra/issues/23)). This is an explicit scope decision, not a passing comparison or a tolerance change. Preserve historical B6 evidence and its exact protocol; keep existing functional, accessibility, responsive, visual-invariant, numerical, security, build and release checks. Reintroduce strict current-version pixel parity after the redesigned UI and its reference captures are approved. Do not mask failures in remaining gates.

Preserve the `astra-public-v1` data format, offline behavior, birth-time uncertainty, IANA timezone handling, deterministic astronomy outputs and validated house systems. Never test using real user profiles.

### Android preview checks

The [preview workflow](.github/workflows/android.yml) builds JavaScript and CSS once in `assets`. The `web` and `android` jobs run in parallel. Both use the [same restore action](.github/actions/restore-web-assets/action.yml) to download the exact artifact ID from that build and check both SHA-256 sums before use. To change the bundle handoff, update both the producer and the restore action.

The `debug` check requires all three jobs to succeed. An APK can be available while the web checks are still running or after a web failure. Use the [preview download instructions](README.md#android-preview) only after the workflow succeeds. To investigate a failure, start with the failed job and its reports. Rerun the whole workflow if the shared asset archive has expired.

### CI scope and evidence

Android Preview, Rust Core Parity and Repository Standards run for pushes and pull requests targeting `main` without path filters. External GitHub Actions are pinned to full commit SHAs and use native Node.js 24 runtimes; retain the corresponding release comment and review the upstream pinned action manifest before changing a version. The same policy applies to local composite actions. Workflow display names use concise English title case without a repository prefix; preserve the required job identifiers `debug`, `rust-core` and `repository-standards` when renaming workflows. The shared web-asset download rejects archive digest mismatches and still verifies the bundle SHA-256 manifest. The Android JVM suite must execute at least one non-skipped test and produce successful XML evidence before the APK is uploaded. JUnit is a test-only dependency for the shell's pure JVM calculations; this is not instrumentation or a physical-device test. The Android job also gates the unsigned release manifest and publishes its static evidence; see the [release manifest security baseline](docs/development.md#release-manifest-security-baseline) for scope and exclusions.

The [historical B6 audit](docs/css-b6-validation.md) compares immutable revisions, not the current application. Preserve its narrow audit-file triggers, manual dispatch, exact comparison rules and evidence. Current-version CSS/UI regression checks remain in Android Preview.

During the front-end migration, Android and Web CI completion is not a prerequisite for starting or continuing isolated Rust research and development ([#23](https://github.com/volcoce/Astra/issues/23), [#52](https://github.com/volcoce/Astra/issues/52)). Strict Rust format, lint, locked unit and numerical parity checks, applicable independent JPL/ERFA validation, and Repository Standards remain mandatory. Existing Android/Web checks remain required for release and for merges wherever main protection requires them. Do not bypass main protection or activate experimental Rust in production.

For merge review, require the current `debug`, `rust-core` and `repository-standards` checks through repository branch protection or an equivalent ruleset. Historical B6 must pass when its audit protocol changes; do not make a path-filtered check universally required. Repository settings are external to this code.

Record physical Galaxy A15 and TalkBack evidence using the [device validation protocol](docs/p0-android-validation.md). A green automated check does not replace the physical record.

## Documentation ownership

Update documentation **where the rule is owned**. README owns the quick start and APK download, the [development guide](docs/development.md) owns build and test instructions, this file owns contribution rules, ARCHITECTURE owns component boundaries, UI_ARCHITECTURE owns interaction contracts, DESIGN owns visual requirements, SECURITY owns disclosure instructions, and AGENTS owns concise agent execution rules. Cross-reference instead of copying.

**Documentation maintenance gate:** any PR that changes public behavior, developer commands, module ownership, data contracts, security assumptions, CI/CD or release behavior must update its owning document in the same PR. The repository-standards workflow automatically verifies required files, internal document links, current repository URLs, declared npm commands and PR titles. Human review remains necessary to verify the meaning and correctness of documentation; an automated check cannot infer architectural intent. CHANGELOG is updated for user-visible releases, not rewritten on every commit.

Historical project plans are evidence, not the current source of truth. If a historical statement contradicts a current contract, correct the current source and document the migration.

## Definition of done

A reviewer can identify why a change exists, run its tests from a clean clone, understand any behavior or compatibility impact, inspect CI evidence, and revert it if necessary. A green build alone is not a physical-device certification or a public release.

### Rust lint policy

Workspace crates must inherit the policy in `rust/Cargo.toml`. Rust 1.85.1 remains pinned; every warning is an error, and unsafe code is denied in first-party Rust targets, with narrow documented exceptions for the existing ten unmangled scalar WASM exports (no unsafe blocks). The required Rust CI checks default and all-feature native targets and the all-feature WASM library, including the optional astronomical probe, without downloading JPL kernels.

Enable high-value Clippy restrictions explicitly: incomplete/debug macros, deliberate memory leaks, undocumented unsafe blocks, unexplained allowances and selected resource/efficiency checks. The workspace denies panic, unwrap, expect, unreachable, unchecked indexing and slicing, unchecked arithmetic, unchecked time subtraction, unchecked casts and process exit across all first-party targets, including tests and research examples. An exception must be narrow, justified with a reason, and preferably use `#[expect(...)]` so obsolete exceptions are detected. No crate-wide blanket allowances. The validated-longitude aspect lookup now returns no match instead of panicking if its internal invariant is violated.

The pedantic and nursery groups are denied. On Rust 1.85.1, the time-subtraction lint is named `unchecked_duration_subtraction` (renamed `unchecked_time_subtraction` in Rust 1.92). Preserve published coefficient values and numerical parity: use checked operations and conversions where appropriate, and require narrow, reasoned exceptions where mathematically bounded operations are necessary. Never use blanket allowances to make CI pass. Function-scoped `suboptimal_flops` expectations preserve the validated non-fused evaluation order of existing numerical formulas; switching to fused multiply-add requires separate reference and parity evidence. This policy does not certify panic freedom or dependency safety.
