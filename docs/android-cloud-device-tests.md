# ASTRA — remote physical Android security smoke (opt-in)

**Scope:** draft PR #109, synthetic test package only. The normal Android Preview and
release keep ENCRYPTED_STORAGE_TEST=false. No merge, data migration, production
encryption, data collection, or deployment is authorized.

## Why Google's successor to Firebase Test Lab

As of 2026-12-18, Firebase Test Lab is deprecated; it shuts down on
2027-09-30. Its successor is Google Cloud Developer Device Platform (DDP).
References: https://firebase.google.com/docs/test-lab/migrate and
https://docs.cloud.google.com/developer-device-platform/device-run/android-instrument .
DDP can execute tests on hosted real physical Android phones. Google's
current official catalog includes Galaxy A15 (a15-34, API 34) and A15 5G
(a15x-34 / a15x-36). This workflow defaults to a15-34 and independently
rechecks that the selected device is PHYSICAL with Android Automation.
A hosted A15 validates that model/OS build, but not the user's exact
One UI firmware, personal device or two-device Smart Switch flow.
Google Cloud billing must be enabled.

## What normal CI builds (without remote charges)

The existing Android Preview workflow retains all emulator crash, backup,
user-restart and recovery tests unchanged. It now also compiles a separate
AndroidJUnitRunner test APK only if both Gradle properties
astraEncryptedStorageTest=true and astraCloudDeviceTest=true are specified.
The output directory is app/build/cloud-test, separate from normal Preview,
release and the established emulator test build.

Android CI validates both test APK package identities and signatures, and
records the exact PR head commit in the ASTRA-cloud-junit-isolated artifact.
This compilation gate is NOT physical device execution.

## One-time cloud setup (no local computer required)

Use Google Cloud Console and Cloud Shell in a browser.

1. Create a Google Cloud project, enable billing, set spending alerts, and
   enable devicerun.googleapis.com and the prerequisite APIs in Google's
   quickstart: https://docs.cloud.google.com/developer-device-platform/quickstart
2. Create a dedicated service account for ASTRA Device Run with narrowly
   scoped project roles, typically roles/devicerun.admin and
   roles/serviceusage.serviceUsageConsumer. Configure the required Cloud Storage
   permissions for test input/results. Do not grant Owner/Editor by default.
3. Configure GitHub Actions OIDC Workload Identity Federation for the owner
   repository volcoce/Astra and GitHub environment astra-physical-lab; permit
   that identity to impersonate the dedicated service account using
   roles/iam.workloadIdentityUser. Do not create JSON key credentials.
   Reference: https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-google-cloud-platform
4. In GitHub Settings -> Environments, configure astra-physical-lab with owner
   approval before billed runs if possible. Supply repo/environment variables:
   - ASTRA_GCP_PROJECT_ID: Google Cloud project ID
   - ASTRA_GCP_WIF_PROVIDER: full projects/NUMBER/locations/global/workloadIdentityPools/POOL/providers/PROVIDER identifier
   - ASTRA_GCP_SERVICE_ACCOUNT: service account email
   - ASTRA_DDP_DEVICE_ID: optional override; defaults to Samsung Galaxy
     A15 a15-34 (Android 14/API 34); use a15x-34 or a15x-36 for the
     Galaxy A15 5G when that version is appropriate and available
5. In Cloud Shell, discover available devices:
   gcloud beta device-run devices list --filter="platform=ANDROID"
   Select a genuine physical automation device. The workflow rejects virtual
   devices and unverified catalog entries.

## Starting exactly one potentially billed run

While #109 is draft, a new workflow_dispatch workflow may not be selectable
until it exists on the default branch. The owner can instead add the GitHub
PR label astra-device-lab-approved to **PR #109**. The resulting labeled event
is restricted to the same-repository head branch ci/android-release-security,
PR number 109, and that exact label. This is the explicit paid-run trigger,
not a continuous CI step. Remove the label before applying it again.

Once the cloud workflow lives on the default branch, Run workflow can also be
used with the checked approve_paid_run input.

The workflow refuses to execute unless a successful Android Preview run exists
for the exact source SHA. It downloads only its verified cloud JUnit fixture,
checks APK hashes and signature attestations, validates a PHYSICAL Automation
device from the live Google catalog, and authenticates with short-lived OIDC.
It executes one JUnit test, with no retry or Orchestrator. FAILED, ERROR, SKIPPED
and missing execution evidence do not satisfy the gate. Cloud artifacts are
stored under the Google Cloud project; set a retention policy.

## Tests covered by the remote JUnit suite

- Isolated fresh test package with no vault or Keystore alias.
- Credential-protected, backup-excluded file and AES-GCM exact synthetic
  write/read-back.
- Non-exportable standard Android Keystore key; no synthetic plaintext in
  the ciphertext file.
- Real Android activity + trusted WebView native state publication.
- Replace/reload and rejection of stale writes.
- Detection of ciphertext tampering without silent reset or overwrite.
- Loss of a synthetic key causes refusal, not key regeneration.

## Explicit non-claims

This suite does NOT validate the multi-process legacy migration recovery,
user-forced stop in system Settings, Galaxy A15 hardware/One UI, OEM Smart
Switch D2D transfer, real cloud backup, release signing, or the complete
MASVS/MASTG matrix. Keep PR #109 draft and the production encryption gate
closed. Detailed emulator tests remain the authority for crash-boundary,
backup and UX coverage until independent physical evidence is available.
