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

Explicit cloud/D2D and legacy backup exclusions cover the documented Android storage domains. The styling bridge uses AndroidX origin-restricted messaging and rejects non-main-frame calls; unsupported providers retain the native OS bar theme rather than installing a broad interface. City fetches reject redirects. Source-rule, JVM, Node and Chromium regression tests passed on the audited runtime commit recorded below; no physical-device result is claimed. Native bar appearance on older providers and actual Android backup, WebView, redirect and import behavior require the above device tests. Coordinate storage/import changes with [#108](https://github.com/volcoce/Astra/pull/108); no storage format migration is introduced here.


## Final automated evidence for the audited runtime

Audited commit `cd760d379ea0a0228c736dd15d1ade06c441b5bf`, 2026-12-17. [Android Preview](https://github.com/volcoce/Astra/actions/runs/50111081543) completed successfully, with 10/10 check names including Rust, repository standards and project status. [Web logs](https://github.com/volcoce/Astra/actions/runs/50111081543/job/154508143447) record 24/24 CSS tests and 249/249 Node tests (including loopback redirect rejection and old-WebView routing fallback), plus successful Chromium smoke, referential, catalog and visual stages. [Android logs](https://github.com/volcoce/Astra/actions/runs/50111081543/job/154508143263) record successful build/lint/JVM gate, 6 APK asset fixture tests, 9 manifest/backup-source fixture tests and 10 packaged-manifest passes. The [manifest JSON](https://github.com/volcoce/Astra/actions/runs/50111081543/artifacts/17143137079) and [JVM evidence](https://github.com/volcoce/Astra/actions/runs/50111081543/artifacts/17143122056) are retained. Unsigned release SHA-256: `79454f1e8538c21246547ed66221296f321f2771ef71afb1a35ea8e1e96e05d7`. The [debug preview](https://github.com/volcoce/Astra/actions/runs/50111081543/artifacts/17143003600) has a public test signature and distinct package: it is not a production release.

The intermediate `996e177` Web CI failure was caused by obsolete test contracts. The final head corrected tests, not production behavior. Historical evidence remains scoped to its exact commit and artifact; this documentation-only follow-up does not reassign the APK digest.

## MASVS v2 control assessment

Reference snapshot consulted 2026-12-17: [MASVS control index and testing profiles](https://mas.owasp.org/MASVS/03-Using_the_MASVS/), [MASTG test catalog](https://mas.owasp.org/MASTG/tests/), [MASWE v1 announcement](https://mas.owasp.org/news/2026/08/17/maswe-v100-release/). Record the official checklist revision/export at final execution; online catalog entries can change.

Proposed profile for maintainer approval: L1 plus P (privacy), with targeted L2 storage/crypto checks due to sensitive journal contents. R (resilience) is a separate risk-based decision; review it without silently excluding controls. Third-party geocoding, offline calculation, no account, supported OS range and local exports define the current scope; production signing is not yet available. No claim of an OWASP level or certificate.

All 24 controls are dispositioned below. PARTIAL means some evidence exists but the formal control remains NOT TESTED in full. NOT TESTED means no sufficient control-level verification. PASS/FAIL require executed criteria and evidence; N/A requires documented and approved applicability rationale. None of the 24 controls is represented as fully passed or formally N/A. Current count: 15 partial, 9 not tested without sufficient evidence. Test IDs in the next column are MASTG-TEST identifiers (prefix omitted for readability), selected from the current Android/network catalog as relevant starting points, not a claim that every test was executed or that the selected set is exhaustive. Some cross-category references support related risks rather than a direct official mapping.

| MASVS control | Disposition | Observed evidence | MASTG test references / method | Remaining action and retest |
| --- | --- | --- | --- | --- |
| MASVS-STORAGE-1 | PARTIAL | JSON in WebView localStorage; no app-level encryption observed; OS sandbox/credential encryption not measured. | 0207, 0200, 0202 | Inspect synthetic data at rest on a disposable device, export location and accessibility; decide encrypted journal/export design. |
| MASVS-STORAGE-2 | PARTIAL | Packaged backup flags and both rule references pass; source-domain tests pass; deletion UI exists. | 0216, 0262, 0203, 0231 | Decode packaged rule XML; test real backup/restore and D2D, logs, caches, keyboard and residual data after deletion. |
| MASVS-CRYPTO-1 | NOT TESTED | HTTPS platform trust used; no dedicated storage cryptography observed. | 0208, 0212, 0221, 0232 | Inventory shipped cryptographic uses and validate algorithms, entropy and parameters where applicable; coordinate storage threat decision. |
| MASVS-CRYPTO-2 | NOT TESTED | No app data key lifecycle identified; preview key explicitly test-only. | 0212, 0307, 0308 | Review actual key ownership, Android Keystore policy, generation, rotation, invalidation and recovery if application encryption is introduced. |
| MASVS-AUTH-1 | PARTIAL | No account/server authorization in reviewed design; only launcher exported in release. | 0364, 0365, 0366 | Confirm no privileged IPC or authenticated backend; assess physical-access threat and local user boundary. |
| MASVS-AUTH-2 | NOT TESTED | No local biometric/password gate identified; device lock not measured. | 0326, 0327, 0329 | Decide whether sensitive journal access needs local authentication; only mark N/A with approved rationale. |
| MASVS-AUTH-3 | NOT TESTED | No payments or privileged remote transactions identified; export/delete are sensitive local actions. | 0327, 0329 | Evaluate step-up needs for export, deletion and future features; record applicability decision. |
| MASVS-NETWORK-1 | PARTIAL | HTTPS geocoding, credentials omitted, no-referrer, cleartext flag false; real Node redirect rejection passed. | 0235, 0236, 0218, 0284, 0286 | Inspect Android TLS and destination traffic, failed certificates, all URL-loading paths and redirects; Node is not WebView evidence. |
| MASVS-NETWORK-2 | NOT TESTED | No pinning configuration observed; sole stated API is third-party Open-Meteo. | 0242, 0244 | Verify endpoint ownership and threat model; document third-party pinning applicability and availability trade-offs; no blind pass or mandatory pinning assumption. |
| MASVS-PLATFORM-1 | PARTIAL | Manifest contains only launcher and INTERNET; no exported service/provider/receiver in evidence. | 0364, 0365, 0366, 0357 | Exercise exported launcher with untrusted input, intents and external browser handoff; review packaged components and IPC. |
| MASVS-PLATFORM-2 | PARTIAL | Origin/main-frame message checks; no legacy addJavascriptInterface; file/content access disabled, Safe Browsing enabled. | 0334, 0250, 0251, 0252, 0253, 0320, 0398, 0400 | Inspect packaged bytecode and run WebView origin/frame, navigation, TLS and storage cleanup tests on supported providers. |
| MASVS-PLATFORM-3 | PARTIAL | Sensitive journal visible in UI; no screen-capture restriction in reviewed MainActivity; accessibility must be preserved. | 0289, 0291, 0292, 0340, 0258 | Test recents, screenshot/recording, overlays and keyboard caching; decide scoped protection rather than blanket accessibility breakage. |
| MASVS-CODE-1 | PARTIAL | Gradle declares minSdk 26 and targetSdk 37; build passes. | 0245 | Verify supported OS/security patch policy and WebView provider versions on real devices; evaluate minimum-version decision. |
| MASVS-CODE-2 | NOT TESTED | Dependencies pinned in package.json/lockfile and Gradle; no current advisory/SBOM evidence read. | 0272, 0274 | Resolve releaseRuntimeClasspath, enumerate packaged JS and transitive Android components, scan against dated advisory sources; separate dev-only dependencies and inactive Rust. |
| MASVS-CODE-3 | NOT TESTED | Private preview distribution; no enforced-update mechanism observed. | 0382, 0392 | Define release/update policy and obsolete-version handling before public release; decide offline compatibility. |
| MASVS-CODE-4 | PARTIAL | Import size/version/profile checks, confirmation and Chromium rejection tests passed; not exhaustive. | 0337, 0398, 0400 | Exercise valid/cancelled/hostile JSON, malformed types, storage exhaustion and rendering; coordinate with open PR #108 and retest its merged state. |
| MASVS-RESILIENCE-1 | NOT TESTED | No root/attestation checks established by reviewed sources. | 0324, 0325, 0351 | Decide whether R controls apply; assess device compromise without assuming detection is a reliable security boundary. |
| MASVS-RESILIENCE-2 | PARTIAL | Unsigned release built; signing configuration separates test and production; no production signature inspected. | 0224, 0225, 0338 | Verify signer certificate/digest and scheme on authorized final artifact; assess tampering and storage integrity. |
| MASVS-RESILIENCE-3 | NOT TESTED | Release minification and shrinking explicitly disabled; not an obfuscation claim. | 0368, 0369, 0288 | Risk decision for R profile and reverse engineering; inspect release contents; do not obstruct open research without justified need. |
| MASVS-RESILIENCE-4 | PARTIAL | Manifest debug/test-only flags pass; source uses FLAG_DEBUGGABLE for WebView debugging. | 0226, 0227, 0352, 0353 | Verify production-signed artifact and runtime DevTools; decide additional anti-analysis controls only if justified. |
| MASVS-PRIVACY-1 | PARTIAL | Only INTERNET requested; no dangerous runtime permission in decoded manifest. | 0254, 0255, 0318, 0319 | Verify actual SDK access, absence of tracking and data minimization, including city query capture. |
| MASVS-PRIVACY-2 | PARTIAL | No account required; city search sends query, credentials omitted; no app identifiers in reviewed request builder. | 0206, 0318, 0319 | Observe egress and third-party data handling, IP disclosure and retention; assess linking risks. |
| MASVS-PRIVACY-3 | PARTIAL | UI discloses city provider and warns JSON export contains personal data; no dedicated privacy policy file in audited tree. | 0206; manual privacy disclosure review | Review in-app notices before first disclosure, export warnings, third-party policy, and distribution declarations; complete privacy notice. |
| MASVS-PRIVACY-4 | PARTIAL | Import confirmation and local deletion/export controls present; rejection/cancel tests pass. | manual data-control and consent review; 0320 for WebView cleanup | Test actual export, delete, residual data, choices and persistence; record explicit user control of network/backup and retention. |

## Executed evidence mapped to narrow test objectives

| Test reference | Actual scope and result | Limitation |
| --- | --- | --- |
| [0226](https://mas.owasp.org/MASTG/tests/android/MASVS-RESILIENCE/MASTG-TEST-0226/) | PASS: packaged manifest debuggable false; testOnly false also checked. | Unsigned APK only; repeat on final signed artifact. |
| [0235](https://mas.owasp.org/MASTG/tests/android/MASVS-NETWORK/MASTG-TEST-0235/) | PASS of cleartext manifest assertion; reviewed source manifest has no network-security override. | Effective network and packaged configuration audit remains incomplete. |
| [0254](https://mas.owasp.org/MASTG/tests/android/MASVS-PRIVACY/MASTG-TEST-0254/) | PASS: decoded release requests only INTERNET; no dangerous permission observed. | Does not demonstrate actual SDK access/data minimization. |
| [0262](https://mas.owasp.org/MASTG/tests/android/MASVS-STORAGE/MASTG-TEST-0262/) | PARTIAL: source XML exclusion regression and packaged rule references pass. | Inspect compiled rules and exercise backup/restore under actual transports; 0216 remains NOT TESTED. |
| [0334](https://mas.owasp.org/MASTG/tests/android/MASVS-PLATFORM/MASTG-TEST-0334/) | PARTIAL: source origin/main-frame message decision, JVM regression and legacy-bridge absence assertions. | Packaged code and actual frame/origin isolation not tested. |
| [0227](https://mas.owasp.org/MASTG/tests/android/MASVS-RESILIENCE/MASTG-TEST-0227/) | PARTIAL: source conditions debugging on FLAG_DEBUGGABLE. | Independent packaged code inspection and runtime production debugging not tested. |
| ASTRA redirect and imports | PASS: Node HTTP loopback test; Chromium invalid format/size and confirmation cancellation regression. | Not a live Android TLS, network, file-picker or complete injection assessment. |

## Risk register and release decision

Severity is provisional and based on the stated threat model; these are source observations and evidence gaps, not demonstrated exploitation. Reassess likelihood and impact on the final candidate.

| Finding | Preliminary severity | Remediation or decision | Retest / closure evidence |
| --- | --- | --- | --- |
| A49-01: journal/profile serialized without app-layer encryption; JSON export in plaintext | Medium; higher under compromised/unlocked-device or exposed-export threat | Review encrypted persistence/export with storage owner #108; do not break v1 compatibility. Explicitly document export handling and decide platform-only vs additional protection. | 0207/0200 and synthetic export tests; approved risk rationale or migration evidence. |
| A49-02: no demonstrated Android backup/D2D behavior | Unrated evidence gap | Run both OS backup generations and real OEM transfer. | 0216, compiled rules, redacted sentinel results. |
| A49-03: no screen-capture/recents protection in reviewed Activity | Medium, provisional | Review scoped redaction/protection and accessibility; consider no blanket screenshot ban without product decision. | 0289/0291/0292 on journal screen and accessibility regression. |
| A49-04: no resolved release SBOM/advisory assessment | Unrated evidence gap | Generate dependency inventory, date scanner sources and triage actual reachable vulnerabilities; do not assume pinned means safe. | 0272/0274, reproducible inventory and remediation retest. |
| A49-05: incomplete privacy notice/distribution disclosures | Medium, provisional | Explain city query and network metadata, provider, offline state, export/deletion and retention; verify user-facing placement. | Manual privacy review plus 0206 network evidence. |
| A49-06: production signer and runtime WebView/TLS unverified | Unrated evidence gap | Verify signed candidate separately; execute controlled Android isolation and TLS protocol. | 0224/0225/0227, 0334, 0236, 0284 and device record. |

No risk is accepted by this document. The maintainer must approve the profile, applicability and residual risks; actual device and final-signed artifact testing plus the complete applicable test inventory remain release gates. Do not mark #49 complete based on a green CI or this matrix. Reassess after #108 and any later runtime changes.


## Supply-chain follow-up

The new Android supply-chain stage creates a scoped CycloneDX inventory from the resolved release classpath and the npm runtime lock and queries OSV with exact public component versions. See [development instructions](development.md#supply-chain-and-signer-evidence). This is an implemented procedure; its first actual results must be retrieved from CI before CODE-2 is reassessed. Dev/test dependencies, inactive Rust and the system WebView provider are not included in this release SBOM. No clean-scan result is inferred. Advisory matches require severity, reachability, fix and retest decisions.

## Storage encryption design review with #108

Reviewed [local-state.js at the #108 head](https://github.com/volcoce/Astra/blob/e7a7e474bdc2349722bf07973afa2011f017f812/app/src/main/assets/local-state.js). The refactor centralizes load/save/clear and v1 JSON import/export, but retains synchronous localStorage and plaintext exports. Keep the refactor separate from encryption and preserve its v1 compatibility tests. Do not write a second competing storage layer before #108 is integrated.

Proposed Android vault: keep only non-sensitive theme preferences in WebView storage; move sensitive serialized state to an app-private, credential-protected, backup-excluded file using authenticated AES-256-GCM and a non-exportable Android Keystore key. See [Android cryptography](https://developer.android.com/privacy-and-security/cryptography) and [Keystore](https://developer.android.com/privacy-and-security/keystore). Use a fresh provider-generated nonce per encryption and authenticated format/version metadata. Expose a narrow async storage protocol only to the trusted origin/main frame, with bounded input and no arbitrary path, key, or network access. The current native UI bridge remains separate. Browser storage remains a distinct capability; never embed an encryption key in JS or store it alongside ciphertext.

Migration requires a versioned envelope, atomic writes, validation before commit, durable read-back and only then removal of old plaintext, rollback/recovery and explicit handling of unavailable/invalidated keys. Never silently replace unreadable records with empty state. Test interrupted migration, duplicate writes, tampering, nonce uniqueness, authentication failure, storage exhaustion, update/reinstall, key invalidation and absence of plaintext remnants. Device compromise while unlocked or in-process injection is not solved by at-rest encryption. Keep user-directed v1 export/import compatible and clearly warn that v1 is plaintext; evaluate a separate passphrase-encrypted portable format rather than tying backups to a device key. No encryption or migration was implemented here; approval and device evidence are required before changing data contracts.

## Privacy follow-up

A [preview privacy notice](privacy.md) describes local data, the provider's ordinary network metadata, unencrypted export and deletion limitations. In-app city and export text now discloses these points. Before distribution confirm the actual runtime traffic, provider policy, localized notice placement and publisher identity/contact; privacy controls remain partial.

## Production signature verification

Only the preview test signer is verifiable with currently available artifacts. The new CI stage verifies its certificate and v2 signature using the existing public test key. For an authorized final signed candidate, obtain the expected signer fingerprint independently (not from the APK under test) and the forbidden preview fingerprint from the public fixture. Run:

```bash
python3 scripts/verify-apk-signature.py "$ANDROID_HOME/build-tools/37.0.0/apksigner" \
  /path/to/authorized-release.apk /path/to/signature-report.json \
  --expected-cert "$EXPECTED_RELEASE_CERT_SHA256" \
  --forbid-cert "$PREVIEW_CERT_SHA256"
```

Also rerun the packaged manifest, asset and device checks on that exact artifact and bind evidence to its SHA-256. The expected fingerprint is public certificate metadata; never disclose the private key or passwords. No production key, signed release candidate, Android device or emulator was available in this assessment; actual production signature and physical test outcomes remain NOT TESTED.

## First resolved SBOM and advisory observation

[Workflow 50113933387](https://github.com/volcoce/Astra/actions/runs/50113933387), PR head `8bcbd8cff86a4d42ca6e9ec99903c59e3f4239c4`, checked-out PR merge commit `c576455ade4c222a0b73a2a4e36cb8015dff1c5f`. The [supply-chain archive](https://github.com/volcoce/Astra/actions/runs/50113933387/artifacts/17144921123) was downloaded and its ZIP SHA-256 independently matched the published digest `4bf6ef983714be9b9762367163391c2ccd90e22678c24574856e68a7729ebd9b`. The four files were inspected: resolved Maven list, CycloneDX inventory, OSV response summary and preview-signature report. At 2026-12-17T17:29:11Z OSV returned no known matches for 14 exact versions (13 Maven modules and npm astronomy-engine 2.1.19); unsigned APK SHA-256 `a5bb7121a5117d5605bd4464fd531848206ff77abcab120e468904ab44cbfeda`. No dependency upgrade is justified by this scan alone. Several old transitive AndroidX modules warrant maintenance review, not an unverified vulnerability claim. This does not cover build/test dependencies, inactive Rust or OS/WebView security and does not establish full MASVS CODE-2 compliance.

The preview signer comparison failed after the advisory scan passed. Build-tools 37 can emit scheme-specific certificate labels rather than the older numbered signer labels. The verifier is being corrected to support both formats, reject mismatches across schemes and record the actual public certificate output on failure. The original failing artifact does not contain raw apksigner output; the precise cause must be confirmed by rerunning CI. No change to signing keys or Gradle signing configuration is made. The failed run is not a valid preview delivery.


## Encrypted storage implementation — inactive platform adapter

The synchronized baseline `6565365` passed all ten distinct CI checks ([run 50118073015](https://github.com/volcoce/Astra/actions/runs/50118073015)) after #108 merged; main `045fa5c` passed nine checks. The new `EncryptedStateVault` and `AndroidEncryptedStorage` implement an opaque, versioned AES-256-GCM envelope, provider-generated nonce and authenticated header, a non-exported Android Keystore alias, credential-protected no-backup directory, serialized AtomicFile operations and authenticated read-back. State JSON ownership and the portable v1 format remain with the existing local-state module. The adapter rejects stale writes, corrupt or unknown envelopes, unavailable keys, uncertain file reads and oversized snapshots instead of silently resetting state. It never replaces a lost key for existing ciphertext.

Migration accepts exact validated legacy bytes and removes them only after authenticated read-back and an atomic compare/remove callback from the legacy owner. Interrupted cleanup with identical snapshots is retryable without rewriting the vault; conflicting snapshots are preserved for explicit recovery. A dropped or failed write cannot authorize cleanup. The implementation is intentionally not called by MainActivity or the browser module yet: the current live path remains localStorage. No real data is migrated or removed. The pure-JVM tests use real AES-GCM with a test-only key and injected storage/legacy failure cases; they do not prove Android Keystore or Android AtomicFile crash durability.

Activation gate: implement a narrow async origin/main-frame storage transport, serialize writes and legacy cleanup across page reloads, retain the exact original bytes until validation and read-back, and report persistence errors without claiming a save succeeded. Test on a disposable Android instance, supported WebView providers and Galaxy A15, including process death at each migration boundary, actual key invalidation and recovery, quota and no-backup/D2D behavior. Verify app startup and rollback, export/import and deletion without silent plaintext fallback. The vault is not a passphrase-portable backup or an unlocked-device security boundary. Its 16 MiB input limit is a conservative safety bound, not a truncation policy; larger data must remain intact for explicit recovery. An interrupted first-write artifact with no committed file is an explicit recovery case, not grounds for assuming the vault is absent.

References: [Android Keystore](https://developer.android.com/privacy-and-security/keystore), [KeyGenParameterSpec](https://developer.android.com/reference/android/security/keystore/KeyGenParameterSpec), [AtomicFile](https://developer.android.com/reference/android/util/AtomicFile). A49-01, STORAGE and CRYPTO remain open pending activation and real-device evidence.


## Asynchronous storage transport — activation gate

Baseline `221b2d0`: 10/10 distinct CI checks passed; [Android job](https://github.com/volcoce/Astra/actions/runs/50120667836/job/154541930305) recorded 17 JVM tests, successful release/preview verification and 14 OSV queries with zero known matches. New NativeStorageChannel uses the AndroidX origin-specific message listener and frame-bound reply proxy, a single worker, one in-flight request, lifecycle generation checks and a strict top-level origin/page policy. NativeStorageProtocol accepts only versioned load and compare/replace snapshot requests, bounded UTF-8 bytes and correlated responses with revision hashes. It exposes no paths, key management or legacy removal. The JS factory preserves raw JSON, refuses concurrent operations, ignores stale replies and stops after uncertain outcomes instead of retrying or falling back to defaults. Revision hashes are concurrency tokens, not secrets or authentication credentials. Snapshot shape validation is not full semantic v1 validation; the state owner must perform that before migration. A running atomic write can finish after navigation; reload and reconcile rather than replay it. Same-origin script compromise remains in scope.

The transport is wired in MainActivity behind ENCRYPTED_STORAGE_ENABLED=false and the JS factory is not selected by the live application. This is a staged implementation, not activated encryption. Six JVM protocol and four Node client tests are added; Android execution of the actual channel, startup coordination, sole-writer migration, deletion and recovery UI are still required. Do not enable the flag alone: validate a complete state-owner integration with synthetic data, process interruption, frame/navigation tests and actual Keystore/AtomicFile evidence before enabling migration. See [AndroidX WebViewCompat](https://developer.android.com/reference/androidx/webkit/WebViewCompat).
