#!/usr/bin/env bash
set -euo pipefail
# Run from the prepared Codespace. The target clone never contains these helper files.
target=1add1b2c9c418113930365399a5225b6e24322e4
out=$(mktemp -d "$HOME/astra-reproduction.XXXXXX")
printf 'Evidence directory: %s\n' "$out"
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
export PATH="/opt/node/bin:/opt/gradle/gradle-9.3.1/bin:$JAVA_HOME/bin:$PATH"
export TZ=UTC LANG=en_US.UTF-8
export CARGO_HOME="$out/cargo" RUSTUP_HOME="$out/rustup"
export GRADLE_USER_HOME="$out/gradle" npm_config_cache="$out/npm-cache"
export PLAYWRIGHT_BROWSERS_PATH="$out/playwright"
export ANDROID_HOME="$out/android-sdk" ANDROID_USER_HOME="$out/android-user"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export PATH="$CARGO_HOME/bin:$PATH"
unset ASTRA_SCREENSHOT_DIR
(
  date -u --iso-8601=seconds
  cat /etc/os-release
  uname -m
  git --version
  node --version
  npm --version
  python3.12 --version
  java -version
  gradle --version
  git clone https://github.com/volcoce/Astra.git "$out/repo"
  cd "$out/repo"
  git checkout --detach "$target"
  test "$(git rev-parse HEAD)" = "$target"
  test -z "$(git status --porcelain --untracked-files=all)"
  git rev-parse HEAD
  mkdir -p "$ANDROID_HOME/cmdline-tools"
  cp -a /opt/android-cli/latest "$ANDROID_HOME/cmdline-tools/latest"
  curl -fsSL --retry 3 https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init -o "$out/rustup-init"
  curl -fsSL --retry 3 https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init.sha256 -o "$out/rustup-init.sha256"
  printf '%s  %s\n' "$(awk '{print $1; exit}' "$out/rustup-init.sha256")" "$out/rustup-init" | sha256sum --check --strict
  chmod +x "$out/rustup-init"
  "$out/rustup-init" -y --profile minimal --default-toolchain none --no-modify-path
  rustup --version
  python3.12 -m venv "$out/venv"
  source "$out/venv/bin/activate"
  bash scripts/validate.sh all --with-deps
  git diff --exit-code
  git diff --cached --exit-code
  sha256sum app/build/outputs/apk/debug/*.apk
  date -u --iso-8601=seconds
  echo 'INDEPENDENT REPRODUCTION: PASS'
) 2>&1 | tee "$out/reproduction.log"
