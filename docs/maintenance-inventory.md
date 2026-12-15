# Maintenance inventory

Snapshot of [fa854bb](https://github.com/volcoce/Astra/commit/fa854bbd853e72b7ab189d7274818ec65e096bc3) for [issue #23](https://github.com/volcoce/Astra/issues/23). Findings describe that revision. Recheck consumers and branch tips before acting on them.

## Unused code and repeated rendering

The following command inspected all 51 tracked JavaScript files with ESLint 9.39.1 installed outside the project. Generated bundles, unused parameters and catch bindings were excluded. It found eight unused bindings, no unreachable statements and no duplicate object keys. This check cannot prove the absence of dead code across module or platform boundaries.

```sh
eslint --no-config-lookup \
  --rule 'no-unused-vars: [error, {args: none, caughtErrors: none}]' \
  --rule 'no-unreachable: error' --rule 'no-dupe-keys: error' \
  $(git ls-files '*.js' '*.mjs')
```

| Source | Evidence at the snapshot | Action in the UI cleanup |
| --- | --- | --- |
| `app/src/main/assets/app.js` | `sunSign` was discarded. The daily solar widget already uses `solarDayBand`. The coordinate helper `loc` had no calls. | Remove both. Keep the solar widget and `polar`. |
| `renderNatalChart` in the same file | `blocks` built unused buttons. Its private formatter and the extra midheaven entry only fed discarded output. | Construct the visible summary directly. Include the ascendant only when houses exist. Reuse `zodiacNames` for the summary and positions. |
| `renderNatalChart` and `renderAspectMatrix` | `full` built an unused second view, including a matrix. The explorer separately built its matrix even for Planets and Houses. | Render one matrix in Aspects only. Pass the same filtered contacts to the list and matrix. |
| `tests/css-architecture.test.mjs`, `tests/design-p1.test.mjs`, `tests/design-p2.test.mjs` | Three unused HTML reads and one unused stylesheet read. The ordering assertions use `CSS_SOURCES`. | Remove those reads. Keep every assertion. |

The browser checks in `tests/ui-smoke.py` cover the natal summary with and without a known time, a filter returning no contacts, restoring all contacts and selecting a matrix cell.

## Dependencies retained

| Direct dependency | Verified consumer |
| --- | --- |
| astronomy-engine | `astro/runtime.mjs` computes positions and lunar phases. |
| esbuild | The JS bundle command and `scripts/build-css.mjs` build the shipped assets. |
| stylelint | The CSS lint command runs its CLI. |
| postcss | CSS ownership, debt and historical cascade tests inspect parsed stylesheets. |
| axe-core | `tests/ui-referential.py` and `tests/ui-final-matrix.py` inject the local script into Chromium. |
| androidx.webkit | `MainActivity.java` uses `WebViewAssetLoader` for packaged assets. |

The Rust workspace lockfile lists only `astra-core`. This review covers direct npm packages and application libraries. It does not classify transitive packages or build plugins.

## Follow-up candidates

- **Engine constants.** The ten body identifiers have the same order in `runtime.mjs`, `aspect-readings.mjs` and `natal-learning.mjs`. The five aspect names and allowed angles also overlap with `core.mjs`. Preserve export names, ordering, mutability and the extra `all` filter when consolidating. Keep independent expected values in tests.
- **Planet names.** The UI's `planets` duplicates `BODY_FR`. The synthetic browser engine omits that property. Add coverage of the real browser interface before relying on it in the UI.
- **Public exports.** No source consumer was found for `locationLabel` or `GEOCODING_PROVIDER` outside their declarations. Both are in the [engine contract](rust-core-contract.md). Retain them pending API review.
- **Assets.** All 138 tracked files have distinct Git blob IDs. The HTML has no link to `manifest.webmanifest`, but the server can serve it by path. Check external usage before removal. Keep `css-inventory.mjs`, which is called by `css-coverage.py` during the historical visual audit.
- **Build documentation.** The preview server comment mentions Node 22. [README](../README.md) defines the supported version. The Android workflow still permits an unlocked install if the lockfile disappears. Require the lockfile in a separate CI change.

## Branches at the snapshot

Sixteen non-default branch names and tip SHAs matched the merged PR heads for #6–#21. These are review candidates. Squash merges can have different commit ancestry, and the Rust workflow still names `feat/rust-core-foundation` as a target.

The remaining branch, `diagnostic/b6-chromium141-compositor`, had five commits outside main and was 67 commits behind. Its probe workflow and Python script deserve separate review. No branches were deleted.

## Planet label consolidation follow-up

The UI now consumes the existing browser engine `BODY_FR` dictionary. The synthetic browser fixture supplies the same contract; a runtime test pins the ten labels and their order. CI and strict B6 evidence are pending review.

## Current disposition — 2026-12-15

Rechecked against main [9b47f06](https://github.com/volcoce/Astra/commit/9b47f06e37e9ab470cd6fb4e2b55dd3e8f922f9c). The original snapshot above is historical, not a pending task list. No application behavior, CSS baseline, or dependency version is changed by this reconciliation.

| Finding | Disposition and evidence |
| --- | --- |
| Unused bindings and discarded rendering | Addressed in [#25](https://github.com/volcoce/Astra/pull/25); retain the original audit as evidence. |
| Body order and aspect definitions; planet labels | Consolidated in [#27](https://github.com/volcoce/Astra/pull/27) and [#29](https://github.com/volcoce/Astra/pull/29); engine catalog tests and browser checks remain in CI. |
| Unlocked npm installation | Addressed in [#26](https://github.com/volcoce/Astra/pull/26); the shared validation script now owns current-version validation. |
| Direct dependencies | The five direct npm dependencies listed above remain in package.json at exact versions. Android retains AndroidX WebKit and now includes JUnit 4.13.2 for the actual native JVM test introduced by [#32](https://github.com/volcoce/Astra/pull/32). Rust has no external crate dependency. No unsupported dependency removal proposed. |
| Engine exports | Retain contract exports pending explicit API migration; no consumer in the original snapshot is not proof of dead public API. |
| Tracked files | Recursive Git tree contains 154 tracked blobs with 154 distinct blob IDs; this checks exact byte duplicates, not semantic redundancy. Retain the web manifest (served MIME type supported by the dev server; external consumers not established) and historical CSS tooling. |
| CSS residuals and B2 delta | Disposition recorded in [the historical validation report](css-b6-validation.md#historical-evidence-disposition-2026-12-15-issue-36); 172 residuals retained, including 20 uncertain. No deletion based solely on coverage. |
| Documentation and boundaries | [#30](https://github.com/volcoce/Astra/pull/30) and [#31](https://github.com/volcoce/Astra/pull/31) added documentation checks and engine dependency/cycle tests. See [ARCHITECTURE.md](../ARCHITECTURE.md) for limits. |
| Historical branch references | Current Rust workflow triggers only on main and manual dispatch, not the former foundation branch. |

### Branch inventory

Before this documentation change, 18 non-default branches existed. Sixteen current tips exactly matched merged PR heads (#6–#21); they are archive/delete candidates after owner review, not evidence that every commit is ancestral to main after squash merging. Retain diagnostic/b6-chromium141-compositor (no matching merged PR head; separate diagnostic history) and validation/independent-reproduction (no matching merged PR head; reproducibility helper). No branches deleted. Do not remove independent evidence or a branch still in use.

The ruleset [Protect main](https://github.com/volcoce/Astra/rules/29527320) was checked active: default branch, no bypass actors, squash PRs, resolved review threads, linear history, deletion and force-push protection, strict required checks debug, rust-core and repository-standards. The three post-merge workflows at the reviewed revision passed. Required approving review count is zero; human review is a documented policy, not an enforced second-person approval. No settings changed.

This is a bounded inventory and disposition review, not a proof of complete dead-code absence. The original ESLint scan was not rerun here. Future removals require fresh consumer and behavior evidence. Physical-device validation and UI accessibility remediation are tracked separately in #37 and #42.
