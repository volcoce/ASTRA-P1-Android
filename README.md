# ASTRA

ASTRA is a French-language astrology app for Android and the web. Explore your birth chart, track lunar phases and planetary transits, and keep a private journal.

ASTRA calculates charts offline and saves your profile and notes on your device. No account is required. City search uses Open-Meteo and needs an internet connection. See the [privacy notice](docs/privacy.md) for storage, city lookup, exports and deletion.

## Android preview

Open the latest successful [Android Preview run on `main`](https://github.com/volcoce/Astra/actions/workflows/android.yml?query=branch%3Amain+status%3Asuccess). Under **Artifacts**, download `ASTRA-PREVIEW-debug-Android17-stable-signature` and unzip it to get the APK.

Export a backup before uninstalling a previous build. Keep the JSON file private.

## Quick start

To run ASTRA in a browser, use Node.js 24.15 or later in the 24.x series and npm.

```bash
git clone https://github.com/volcoce/Astra.git
cd Astra
npm ci
npm run dev
```

Open [127.0.0.1:4173](http://127.0.0.1:4173/).

[Build and test](docs/development.md) · [Architecture](ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)
