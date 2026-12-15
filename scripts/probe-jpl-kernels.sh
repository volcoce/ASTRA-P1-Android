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
