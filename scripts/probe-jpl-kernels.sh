#!/usr/bin/env bash
# Explicit network-enabled research acquisition; never needed at app runtime.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
base=https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets
for entry in 'de440s 3917ee56769db332790c751e2168843d' 'de442s cc49327e06088124c0e39d8dde9f0b58'; do
  read -r name md5 <<< "$entry"
  curl --fail --location --retry 2 --connect-timeout 15 --max-time 120 --max-filesize 50000000 \
    "$base/$name.bsp" --output "$work/$name.bsp"
  printf '%s  %s\n' "$md5" "$work/$name.bsp" | md5sum --check
  sha256sum "$work/$name.bsp"
  wc -c "$work/$name.bsp"
  (cd rust && cargo run --quiet --release --locked --example spk_probe -- "$work/$name.bsp") > "$work/$name.csv"
done
node scripts/compare-spk-probe.mjs "$work/de440s.csv" "$work/de442s.csv"
python -m venv "$work/venv"
"$work/venv/bin/python" -m pip install --disable-pip-version-check spiceypy==6.0.3 numpy==2.2.6
"$work/venv/bin/python" scripts/check-spk-probe.py "$work/de440s.bsp" "$work/de440s.csv" "$work/de442s.bsp" "$work/de442s.csv"

# Research-only SOFA-derived optional dependency, pinned in Cargo.lock.
(cd rust && cargo clippy --locked -p astra-core --all-targets --features jpl-apparent-probe -- -D warnings)
(cd rust && cargo test --locked -p astra-core --features jpl-apparent-probe)
(cd rust && cargo build --locked -p astra-core --release --target wasm32-unknown-unknown --features jpl-apparent-probe)
(cd rust && cargo run --quiet --locked --release --example jpl_apparent_probe --features jpl-apparent-probe -- "$work/de442s.bsp") > "$work/apparent.csv"
"$work/venv/bin/python" -m pip install --disable-pip-version-check pyerfa==2.0.1.5
"$work/venv/bin/python" scripts/check-jpl-apparent.py "$work/de442s.bsp" "$work/apparent.csv"
