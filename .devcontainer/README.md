# Independent clean-clone reproduction

This temporary branch configures a GitHub Codespace on Ubuntu 24.04 x86-64, separate from Actions. It is not a proposed change to main. The image installs Node 24.15.0, Python 3.12, JDK 17, Gradle 9.3.1 and checksum-verified Android command-line tools. The runner creates a new clone of the exact reviewed main commit and fresh caches, a virtualenv and a fresh SDK directory, then invokes the unchanged shared validation script. Rust 1.85.1 and SDK platform/build tools are installed by that script. The environment is not yet built or tested; a real run is required. Base image/Ubuntu patch packages and installer metadata may change; this is a functional reproduction, not a byte-for-byte hermetic build.

From the Codespace terminal run:

```bash
bash .devcontainer/reproduce.sh
```

This installs dependencies, accepts Android SDK licenses via the canonical script and runs all current-version gates. Collect the printed evidence directory, `reproduction.log`, Android XML reports and APK digest. A failure is fatal; do not mark the issue complete until the full script passes. B6 historical and physical Android/TalkBack are separate. Stop or delete the Codespace after collecting evidence; usage may consume your GitHub quota. No credentials or production signing keys are required in the configuration.
