# Security policy

ASTRA is currently a private experimental project. No public security certification or general availability is claimed.

## Reporting vulnerabilities

Do not disclose exploitable vulnerabilities, personal data or secrets in a public GitHub issue. Contact the repository maintainer privately through the repository's available private communication channel. If private GitHub vulnerability reporting is enabled, use that mechanism.

## Current security boundaries

- User profile, journal and export data are sensitive; do not upload them to test fixtures or CI artifacts.
- The Android preview uses a **test-only signature**. Never treat it as a production signing key or publicly trusted release.
- Avoid introducing remote code, analytics, new permissions or network dependencies without necessity and review.
- Keep dependency versions pinned; review upstream advisories and the license of every addition.
- Require explicit authorization before changing repository permissions, branch protections, secrets, signing or release publication.

The [Android security audit record](docs/android-security-audit.md) records the verified static baseline, remaining verification and device test protocol. It does not imply a certification.

See [CONTRIBUTING.md](CONTRIBUTING.md) for coding and review standards. A complete mobile application security assessment remains future work; passing CI is not proof of security certification.
