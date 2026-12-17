# Android security audit evidence and protocol

Tracking: [#49](https://github.com/volcoce/Astra/issues/49), [#109](https://github.com/volcoce/Astra/pull/109). Reference: [OWASP MASVS](https://mas.owasp.org/MASVS/), [MASTG](https://mas.owasp.org/MASTG/), [Android backup](https://developer.android.com/identity/data/autobackup), [WebView client](https://developer.android.com/reference/android/webkit/WebViewClient), [WebView message listener](https://developer.android.com/reference/androidx/webkit/WebViewCompat).

## Immutable baseline, 2026-12-17

Commit `5b0b73378fd28d76b255815a7c79341aff61eeca`: [Android job](https://github.com/volcoce/Astra/actions/runs/50106681103/job/154492557793), [manifest artifact](https://github.com/volcoce/Astra/actions/runs/50106681103/artifacts/17138949567). Eight synthetic tests ran successfully, the unsigned release assembled, and all nine packaged-manifest checks passed. Five broader control areas were explicitly not tested. APK SHA-256: `e56471f0109b1b8f6a666b6905030d8badbb8ff82f46a82d151dd81a59be0904`. These results apply to this commit and artifact only. The follow-up hardening requires its own CI and device evidence.

## Threat model and coverage

Assets: birth profile, location/time, private journal and drafts, personal calendar, settings and JSON exports. Boundaries: Android app sandbox and backup transport; local HTTPS WebView and native styling bridge; user-selected JSON files; city-query HTTPS endpoint; OS/browser external links; build pipeline, signing and dependencies. Consider malicious imported data, untrusted web content, network attackers, other apps, backup/transfer leakage, compromised devices and dependency compromise. Do not use real profiles or credentials in fixtures.

| MASVS group | Evidence or finding | Remaining evidence |
| --- | --- | --- |
| STORAGE | Static manifest flags passed. State is serialized to WebView localStorage and exported as JSON; no application-layer encryption is shown in this baseline. | Assess sandbox, device encryption, at-rest access, logs, screenshots, backup and transfers; evaluate export risk and encryption requirements. |
| CRYPTO | No dedicated application-level storage encryption or key management established. | Assess need, platform cryptography and key management against the agreed threat model; no pass inferred. |
| AUTH | No account or remote authentication flow identified in the reviewed app. | Confirm full attack surface and applicability, including local access and IPC; record justified N/A per control only. |
| NETWORK | Cleartext manifest flag passed; geocoding is the stated network use. Initial-request interception alone does not enforce subsequent redirect URLs. | Verify actual TLS, redirect behavior, egress, third-party endpoint boundaries and certificate failures. |
| PLATFORM | Launcher/permissions passed. Original JavaScript interface exposes its styling method to frames; restricted origin/main-frame message policy proposed. | Instrument actual WebView, external intents, URI handling, file import/export and supported providers. |
| CODE | Build/lint and eight synthetic manifest tests passed for the baseline. | Verify new negative input tests, dependency advisories, resource limits and release configuration. |
| RESILIENCE | Release debug/test flags passed. | Assess tampering and reverse engineering against agreed risk profile; verify production signing and runtime debugging. |
| PRIVACY | Permissions minimized in baseline; city provider and local data controls documented in code. | Observe actual network payload, data storage, import/export/delete behavior and privacy disclosures. |

No group is fully verified. This is a risk-oriented coverage record, not the complete per-control MASTG execution matrix.

## Device and integration protocol (NOT TESTED)

Record commit, signed test artifact digest and package, Android version/build, device model, WebView version, commands, synthetic fixture ID, expected/observed result, evidence, status, severity, remediation and retest. Use a disposable device or emulator and a distinct test signing key, never a production key or an existing personal installation. Keep results separate for API 26–30, API 31+, and at least one actual OEM device-to-device transfer on supported hardware. For Android 16 QPR2+ cross-platform transfer, assess applicability separately: no corresponding iOS app or cross-platform association has been established.

- **Backup and transfer:** seed a unique synthetic profile, journal entry and draft; exercise available OS backup/restore and actual D2D migration to a clean test destination. Verify that app data is absent after restore; a disabled or unavailable transport is not evidence that an actual D2D test passed. Preserve only redacted metadata and sentinel checks.
- **WebView:** verify styling messages work on the local main document; rejected origins, subframes, invalid messages and navigation attempts must not trigger native effects. Confirm no legacy broad bridge and no unsafe fallback on an older WebView provider. Confirm file/content access and mixed content are blocked. JVM policy tests are not runtime isolation tests.
- **Network:** using controlled synthetic requests, observe the exact city query and destination; test redirect denial, alternate port/host, cleartext, invalid certificates and resource/navigation restrictions. Node loopback tests establish fetch behavior only, not Android egress or WebView interception. Do not change trust stores or disable TLS verification in release code.
- **Imports:** test malformed/oversized/wrong-version files, cancellation, invalid profiles and hostile text fields. Verify rejection preserves the previous state; verify valid import, inert rendering, bounded resources, and no unintended network or native calls. Chromium evidence is not evidence of Android file picker or WebView behavior.
- **Full audit:** select and record the applicable OWASP MAS profile, enumerate each MASVS control and its current MASTG test references, and execute applicable checks on the final candidate. Record each pass/fail/not tested/not applicable with evidence or rationale, finding severity, remediation and retest. No release blocker may be unresolved; no untested item may be counted as a pass. Inspect the production-signed artifact separately before distribution.

## Follow-up hardening and limitations

Explicit cloud/D2D and legacy backup exclusions cover the documented Android storage domains. The styling bridge uses AndroidX origin-restricted messaging and rejects non-main-frame calls; unsupported providers retain the native OS bar theme rather than installing a broad interface. City fetches reject redirects. Source-rule, JVM, Node and Chromium regression tests are submitted for CI; no physical-device result is claimed. Native bar appearance on older providers and actual Android backup, WebView, redirect and import behavior require the above device tests. Coordinate storage/import changes with [#108](https://github.com/volcoce/Astra/pull/108); no storage format migration is introduced here.
