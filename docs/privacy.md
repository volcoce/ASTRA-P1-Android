# Privacy notice — current ASTRA preview

ASTRA is a private experimental Android and browser application. No public release or formal privacy certification is claimed. This notice describes the reviewed implementation and must be reassessed before distribution.

## Data on the device

The birth profile (date, time and location), journal entries and drafts, personal calendar and preferences are stored locally in WebView/browser storage. No account is required. Astronomical computations take place locally. Current storage uses the platform sandbox and device/browser protection; ASTRA does not yet provide a separate application-level encrypted vault. Protect access to the device and browser profile.

ASTRA's Android manifest disables OS backup and declares cloud and device-transfer exclusions. Actual OEM backup and transfer behavior is still being verified; do not interpret this configuration as a completed device audit.

## City lookup and external websites

When a city search is requested, ASTRA sends the city query and fixed search parameters (result count, language and format) to the [Open-Meteo geocoding service](https://open-meteo.com/en/docs/geocoding-api) using HTTPS. The service and network infrastructure receive ordinary request metadata such as the IP address. No birth date, birth time, journal text, user identifier or natal coordinates are added by the reviewed search code. Credentials and referrer are omitted; redirects are rejected. The city provider operates its own service and policies; ASTRA does not establish its retention behavior or promise that it never logs requests. External links open in the browser and are subject to the destination's policy.

No analytics or advertising SDK is intentionally integrated in the reviewed app. Runtime network and dependency audits are still ongoing. In the browser version the hosting service, browser and extensions may have their own data handling.

## Export, import and deletion

The JSON export is plaintext and can include all personal records. It is not automatically sent to a server by ASTRA. Store exported copies securely and share them only deliberately. Importing a backup can replace local records after confirmation. The settings provide a local-data deletion action; it does not delete copies you exported elsewhere, operating-system remnants or provider records. For browser use, browser storage controls are also available. Uninstalling or clearing app storage can cause data loss. Export only if needed and protect the file.

Before public distribution, publish an accessible localized notice, identify the responsible publisher and contact, verify provider terms, document retention, rights and any applicable store declarations. This preview notice is not a legal compliance determination.
