#!/usr/bin/env bash
# Independent native Fortran comparison, with frozen IERS source bytes.
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
dest="${1:?evidence output directory required}"
mkdir -p -- "$dest"
dest="$(cd -- "$dest" && pwd -P)"
ref="$root/tests/fixtures/jpl-iers-subdaily/reference"
(cd "$ref" && sha256sum --strict --check SHA256SUMS)
gfortran --version > "$dest/fortran-version.txt"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
gfortran -std=legacy -O2 -ffp-contract=off -o "$work/reference" \
  "$root/tests/fixtures/jpl-iers-subdaily/oracle.f90" \
  "$ref/CNMTX.F" "$ref/ORTHO_EOP.F" "$ref/PMSDNUT2.F" "$ref/UTLIBR.F" "$ref/FUNDARG.F"
python -E "$root/scripts/check-jpl-subdaily.py" generate > "$dest/epochs.txt"
"$work/reference" < "$dest/epochs.txt" > "$dest/fortran.csv"
(cd "$root/rust" && cargo run --quiet --locked --offline --release \
  --example jpl_subdaily_probe --features jpl-apparent-probe) \
  < "$dest/epochs.txt" > "$dest/rust.csv"
cp -- "$ref/SHA256SUMS" "$dest/source-SHA256SUMS"
python -E "$root/scripts/check-jpl-subdaily.py" "$dest/rust.csv" "$dest/fortran.csv" "$dest/report.json"

# Independent frame/house oracle uses Fortran at the sample's TT epochs.
oracle="${2:?Python interpreter with pinned ERFA required}"
"$oracle" -E "$root/scripts/check-jpl-subdaily-geometry.py" generate > "$dest/geometry-epochs.txt"
"$work/reference" < "$dest/geometry-epochs.txt" > "$dest/geometry-fortran.csv"
(cd "$root/rust" && cargo run --quiet --locked --offline --release \
  --example jpl_subdaily_geometry_probe --features jpl-apparent-probe -- ../tests/fixtures/jpl-eop-selected.csv) > "$dest/geometry-rust.csv"
"$oracle" -E "$root/scripts/check-jpl-subdaily-geometry.py" \
  "$root/tests/fixtures/jpl-eop-selected.csv" "$dest/geometry-fortran.csv" "$dest/geometry-rust.csv"
