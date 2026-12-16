#!/usr/bin/env bash
# Full EOP-only validation with already installed Rust/ERFA dependencies.
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
dest="${1:?output directory required}"
oracle="${2:?Python interpreter with pinned ERFA and NumPy required}"
bash "$root/scripts/acquire-jpl-eop-full.sh" "$dest"
dest="$(cd -- "$dest" && pwd -P)"
# rustup run fails if the pinned toolchain is missing instead of installing it.
(cd "$root/rust" && rustup run 1.85.1 cargo run --quiet --offline --locked --release \
  --example jpl_eop_probe --features jpl-apparent-probe -- "$dest/eop-full.csv" --full) > "$dest/results.csv"
"$oracle" -E "$root/scripts/check-jpl-eop-full.py" "$dest/finals2000A.all" "$dest/eop-full.csv" "$dest/results.csv"

# Explicit mixed mode; preserve the original linear replay and oracle.
(cd "$root/rust" && rustup run 1.85.1 cargo run --quiet --offline --locked --release \
  --example jpl_eop_mixed_probe --features jpl-apparent-probe -- "$dest/eop-full.csv" --full) > "$dest/mixed-results.csv"
"$oracle" -E "$root/scripts/check-jpl-eop-mixed.py" "$dest/eop-full.csv" "$dest/mixed-results.csv" --full

# Compare the actual validated Rust CSVs against the frozen C04 pair.
"$oracle" -E "$root/scripts/check-jpl-bulletin-a-c04.py" "$dest" "$dest"
