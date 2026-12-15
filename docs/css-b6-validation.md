# P0.1-B6 — final validation

Run from the B6 branch, on one machine, with a clean checkout, Node/npm, the existing Playwright Chromium installation and Pillow. Install Pillow in the existing Python virtual environment if missing. Run `python tests/css-b6.py`. Six isolated detached worktrees are created and removed; evidence stays in ignored tests/artifacts/b6. Each run uses npm ci, lint, bundle, npm test and the existing coverage harness (three browser suites). Baseline and B5 are each repeated to detect unstable screenshots. No tolerance is silently applied; pixel masks include alpha differences. Missing captures and size changes fail. Do not interpret an unstable self-comparison as a CSS regression. Preserve evidence before rerunning; --reuse only compares saved evidence.

Inspect summary.json, visual.json, diffs/, b2-observed-delta.json, final-observed-delta.json, residual.csv and residual.json. The residual tags are heuristic and overlap; all entries are retained pending manual review. Exact compiled signatures are not semantic equivalence: reconcile minifier merges and changed selector lists individually. Verify all residual dispositions and the B2 discrepancy before merge.

Source cascade audit: run node tests/css-b6-cascade.mjs. It compares the baseline and B5 source AST after removing only the explicitly listed obsolete selector branches; compares declaration order, layer/media ancestry, rule order and the historical :is specificity. The B3 impossible branch is accepted only at the documented lunar group. The gate is source-level; compiled/runtime equivalence requires visual evidence and review of compiled signature changes.

Do not merge until the source audit, local browser suites, visual repeatability and before/after comparison pass, all residuals are reviewed, B2 is explained, CI is green and Android physical verification is recorded. No claim of exhaustive state coverage is made by screenshots or CDP. The current scripts use synthetic sky fixtures for the smoke and referential tests, not a native WebView device.

## Disclosure capture scroll contract (2026-11-27)

Run 46064190155: both self-comparisons 103/103, both cross-comparisons 102/103. Artifact 15230323016 identifies `screenshots/event-disclosure-padded-desktop-1280.png`, 89,709 changed pixels, bounds (296,2219)–(984,2370), identical document dimensions 1280×2370. The fixed navigation bar is shifted 50 px down in B5; the interior crop (315,2243)–(965,2319) matches bit-for-bit after translating by +50 px. The screenshot fixture resizes the viewport after opening an event disclosure without specifying a scroll position. The evidence strongly indicates different capture scroll offsets; original scroll coordinates were not recorded, so the specific trigger is not proven.

The same external B6 capture worker now records the original scroll and fixed-nav viewport geometry, settles the layout, captures both expanded-disclosure screenshots at the bottom of the document, verifies that the fixed navbar's viewport geometry did not change, and restores the original scroll position. No DOM hiding, CSS override, pixel translation, mask, retry or comparison tolerance is used. All 103 full images remain required in each of four comparisons. The raw scroll diagnostics must be retained for separate review of scroll restoration under P0.3. The original artifact is preserved. Passing this historical audit does not itself test the current swipe code; that is covered by the Android/Chromium CI and physical validation.

## Failed-run evidence retention (2026-12-02)

Run 46957539039 (artifact 15647596918): b5-repeat reported 1270/1576 observed rules and one error. Its diagnostic file contains all seven overview captures but neither disclosure capture. The historical harness caught an exception; the coverage JSON and partial screenshots were inside a worktree removed in finally. The exact failing assertion is not recoverable from that artifact. The worker now prints and retains full suite tracebacks, and copies partial artifacts before cleanup if a capture fails. Coverage errors remain fatal; the four strict 103-image comparisons and zero-pixel threshold remain unchanged. No historical source, production CSS or workflow trigger changes. After this historical audit is green, consider running it only on changes to the audit protocol or explicit manual audits, keeping all current-version UI checks mandatory. That workflow policy change is not part of this fix.

## CI scope after the P0 historical audit

The B6 workflow compares immutable historical Git references; it does not measure the PR's application bundle. Run it when the historical protocol, cascade audit, policy test or workflow changes, or on explicit workflow_dispatch. The four strict comparisons of 103 full images, coverage validity and evidence preservation remain mandatory for these audit runs. Ordinary app changes continue to run Android Preview CI (CSS lint, current-bundle tests, responsive matrix, accessibility, visual regression and Android build). P4 extends current-version validation. Do not mark an unexecuted B6 comparison as passed, or dismiss an actual error in an audit-changing PR. The workflow path restriction takes effect after integration. Audit PRs remain gated on B6 success. No production source changed by this policy.


## Monthly gesture synchronization and bounded concurrency (2026-12-14)

Run [49409958465](https://github.com/volcoce/Astra/actions/runs/49409958465) failed during the B5 repeat smoke suite, before the final comparisons (artifact 16818611219). The assertion immediately after the reverse horizontal calendar swipe failed. The historical app replaces the calendar DOM during refresh and again when its asynchronous calculation finishes. A gesture sent to a stale board is a plausible race; the failure alone does not establish a production navigation defect.

All four historical references contain smoke blob `2e1486cf8f1d101f07520416b8e66db78772486a`. The external capture worker now checks that blob and an exact unique source anchor, runs a temporary sibling fixture with explicit waits for the real loading indicator to disappear between the existing gestures, and retains the original immediate assertions plus post-render assertions. It records `smoke-adapter.json`. No tracked historical sources, production code, pixels, tolerances, or gesture events are changed. There are no repeated gestures or retries.

For performance, `python tests/css-b6.py --workers 2` runs up to two independently built worktrees and browser subprocesses on the same host; the default CLI remains serial (`--workers 1`). Shared Git worktree metadata operations are serialized. All six captures still execute npm ci, CSS lint, bundle, Node tests and all three browser suites, even for repeated refs. No images or test passes are cached. Every capture records `timings.json`; `capture-timings.json` records aggregate wall time, concurrency and failures. CI uses two workers provisionally; compare its measured capture time against the 506-second failed serial capture phase and a successful serial run before claiming a speedup. If concurrency introduces instability, use serial mode and retain the evidence. Both modes require all four 103-image comparisons, zero differences, valid coverage and matching manifests; never combine captures with different concurrency/protocol settings. A green run is necessary but does not prove the race is permanently eliminated.


## Historical evidence disposition (2026-12-15, issue #36)

This record reconciles the historical audit only. It does not change the capture protocol, historical references, production CSS, current-version gates or physical-device requirements. The original [172-rule report](ASTRA-P0.1-B6-rapport.md) remains the individual disposition register, including its original run's limitations.

### Evidence integrity and repeatability

- [Successful historical run 49414398708](https://github.com/volcoce/Astra/actions/runs/49414398708), PR #34 head `62ecc4e5a5820960535469d48995f43ae9185096`.
- [Original evidence archive 16820620254](https://github.com/volcoce/Astra/actions/runs/49414398708/artifacts/16820620254), 66,807,854 bytes, SHA-256 `ef62b85ef2623dae027ff9c8d5e9ab80bdac685f71353d785969ef86b90b1d18`. Downloaded and independently inspected on 2026-12-15; all 679 ZIP entries pass CRC. GitHub lists expiration 2027-03-14. Preserve the unmodified archive outside the expiring Actions store.
- Six manifests identify the pinned baseline, B1, B2, B5, baseline-repeat and B5-repeat commits defined by `tests/css-b6.py`. All six bundle SHA-256 values match, coverage errors and unmatched CDP ranges are empty, and capture protocol digest `5e1ed81cf74f7ce99ea77f44ba01aeff260f241ea4d016573e115c6d7da37130` is identical (two workers).
- Independently decoded all four required 103-image sets from the original ZIP and compared each full image's dimensions and RGBA bytes, with matching file sets: 412/412 equal, zero differing or missing images. The original [source AST cascade job](https://github.com/volcoce/Astra/actions/runs/49414398708/job/152098008295) also reports all 16 CSS files PASS. No new browser captures were performed.

| Reference | Eligible | Observed | Not observed |
| --- | ---: | ---: | ---: |
| Baseline and baseline-repeat (each) | 1798 | 1405 | 393 |
| B1 | 1781 | 1405 | 376 |
| B2 | 1718 | 1404 | 314 |
| B5 and B5-repeat (each) | 1576 | 1404 | 172 |

### Residual dispositions

The original report blob is `08923945cbd13899e1ffcb36c43df0e2acc057f5`. All 172 numbered records in that report were cross-checked against the downloaded `residual.json` in order using a UTF-16 fingerprint of offset, selector, context and compiled CSS text (172/172 matching). All 246 cited candidate source locations were checked for existing nonempty lines in the 16 immutable B5 source files. Candidate locations are not source maps, nor does their existence prove runtime reachability.

Adopt the individual conservative dispositions already recorded in the historical report: 152 retain with functional/compatibility rationale; 20 retain with targeted uncertainty. None is approved for deletion. This is a disposition decision, not a claim that all 172 selectors are reachable. CDP absence, or a token's presence in a template, does not establish semantic deadness or actual selector matching.

For the 20 uncertain entries, a targeted static review of [B5 app.js](https://github.com/volcoce/Astra/blob/8191a4ba01ca6c9ff8897d4d273adfa626d43f62/app/src/main/assets/app.js) reinforces retention pending a separately scoped DOM/coverage review:

| Original report IDs | Static evidence / remaining uncertainty |
| --- | --- |
| 001, 005–007, 069 | Generic tag/planet classes and tag descendant in event detail; no matching rendered structure established by the inspected templates. Do not equate absence in static search with dead code. |
| 002, 011 | Event body and detail-group containers exist (lines 676–720); the exact paragraph/button descendants are not proven by container presence. |
| 012, 030, 035 | Natal card, tiny text, natal-highlight span and calendar render paths exist (lines 1127, 1632, 1709–1792); exact ancestry/conditional reachability requires targeted testing. |
| 039, 108 | Month hero template (935–939) currently emits a div; direct last-child paragraph not established, including dark theme. |
| 049 | Mood, tag-button and natal-aspect templates exist (1174–1176, 1665); theme and descendant state remain unverified. |
| 062 | Solar-note templates (621–623) currently emit span/strong, not b. |
| 093 | Settings-field template (1843–1847) emits a choices div; direct ghost child not established. |
| 157–159 | Action-label templates (1716–1717) currently emit strong; small descendants not established. |
| 162 | Explore template (1785–1792) includes a conditional direct tiny paragraph for approximate sidereal calculation; retain. |
| 166 | Natal home and natal positions/aspects render paths exist (1653, 1675, 1709, 1778); exact home ancestry not established. |

No new CSS deletion or remediation is part of this review. A future removal must have its own source/DOM evidence and current-version validation. Physical Galaxy A15/TalkBack remains tracked separately in #37.

### B2 signature/count reconciliation

Recomputed the multiset difference directly from `b1/coverage.json` and `b2/coverage.json` for used, nontechnical rules with exact keys (context, selector, compiled CSS). This matches `b2-observed-delta.json`: 44 removed/changed signatures and 43 added/changed signatures, net -1 (1405 to 1404 observed rules).

Grouping those differences by identical context and declaration text gives the same 38 groups on both sides. 37 groups have equal rule counts; the sole count-changing group is legacy layer, `@media (min-width:800px)`, declaration `grid-template-columns:repeat(2,minmax(0,1fr))`:

| B1 compiled selector | B2 compiled selector |
| --- | --- |
| `.natal-control-stack` | `.natal-control-stack,.natal-advanced-top` |
| `.natal-advanced-top` | Included in the same compiled rule |

[Immutable B1 source lines 194–204](https://github.com/volcoce/Astra/blob/c5d2735edb9ab7f2be6b1ee8619ead385447279f/app/src/main/assets/style.css#L194-L204) contain two identical grid declarations separated by the obsolete natal-stage and natal-stage-side rules. [Immutable B2 source lines 194–204](https://github.com/volcoce/Astra/blob/666a85ea96787cc889050f9dc58aea2e2bde0e69/app/src/main/assets/style.css#L194-L204) preserve both grid declarations and remove the intervening rules; compilation can therefore group the adjacent equal declarations into one selector list with equal specificity (0,1,0) per branch. Both branches remain in the compiled B2 CSS. The count delta is explained by grouping, not loss of an observed rule's active selector branch. Equal declaration groups alone are not a general proof of cascade equivalence; the historical source AST gate and exact pixel evidence remain separate supporting checks.

Reproduction of this review: inspect the original ZIP's manifests and SHA-256, compare the four full PNG sets using decoded RGBA bytes and dimensions, recompute the signature multiset from both coverage files, group differences by context and declaration text, and cross-check each numbered residual against the historical report and pinned source references. If the capture protocol changes, rerun the six independent captures and all four comparisons; do not weaken the existing gates.

