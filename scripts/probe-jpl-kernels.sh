#!/usr/bin/env bash
# Explicit network-enabled research acquisition; never needed at app runtime.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
base=https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets
for entry in 'de440s 3917ee56769db332790c751e2168843d c1c7feeab882263fc493a9d5a5b2ddd71b54826cdf65d8d17a76126b260a49f2' 'de442s cc49327e06088124c0e39d8dde9f0b58 54d97562a5b094d298b1b8eafa5a2e17e3e010ce85e1a366d07f003ad159323c'; do
  read -r name md5 sha <<< "$entry"
  curl --fail --location --retry 2 --connect-timeout 15 --max-time 120 --max-filesize 50000000 \
    "$base/$name.bsp" --output "$work/$name.bsp"
  printf '%s  %s\n' "$md5" "$work/$name.bsp" | md5sum --check
  printf '%s  %s\n' "$sha" "$work/$name.bsp" | sha256sum --check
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
(cd rust && cargo run --quiet --locked --release --example jpl_apparent_probe --features jpl-apparent-probe -- "$work/de440s.bsp") > "$work/apparent-de440.csv"
"$work/venv/bin/python" -m pip install --disable-pip-version-check pyerfa==2.0.1.5
"$work/venv/bin/python" scripts/check-jpl-apparent.py "$work/de442s.bsp" "$work/apparent.csv"
"$work/venv/bin/python" scripts/check-jpl-apparent.py "$work/de440s.bsp" "$work/apparent-de440.csv"
"$work/venv/bin/python" scripts/check-jpl-horizons-fixture.py "$work/apparent-de440.csv" "$work/apparent.csv" "$work/horizons-control.csv"

# Time scale validation uses ERFA and frozen historical/predicted source rows.
(cd rust && cargo run --quiet --locked --release --example jpl_time_probe --features jpl-apparent-probe -- ../tests/fixtures/jpl-time-cases.csv) > "$work/time-results.csv"
"$work/venv/bin/python" scripts/check-jpl-time.py tests/fixtures/jpl-time-cases.csv "$work/time-results.csv"

# Frozen official EOP rows; verify normalization and independent UT1 oracle.
python scripts/test-jpl-eop-import.py
python scripts/import-jpl-eop.py tests/fixtures/jpl-eop-selected.finals "$work/eop-selected.csv" --version iers-usno-2026-12-15-selected-v1 --source 'USNO finals2000A.all and finals2000A.daily selected rows'
cmp tests/fixtures/jpl-eop-selected.csv "$work/eop-selected.csv"
cmp tests/fixtures/jpl-eop-selected.provenance.json "$work/eop-selected.provenance.json"
(cd rust && cargo run --quiet --locked --release --example jpl_eop_probe --features jpl-apparent-probe -- ../tests/fixtures/jpl-eop-selected.csv) > "$work/eop-results.csv"
"$work/venv/bin/python" scripts/check-jpl-eop.py "$work/eop-selected.csv" "$work/eop-results.csv"

# Mixed-mode leap, gap, endpoint, missing-field and policy checks.
(cd rust && cargo run --quiet --locked --release --example jpl_eop_mixed_probe --features jpl-apparent-probe -- ../tests/fixtures/jpl-eop-selected.csv) > "$work/mixed-selected.csv"
"$work/venv/bin/python" -E scripts/check-jpl-eop-mixed.py "$work/eop-selected.csv" "$work/mixed-selected.csv"
if [[ -n "${ASTRA_JPL_EVIDENCE_DIR:-}" ]]; then
  mkdir -p "$ASTRA_JPL_EVIDENCE_DIR"
  cp "$work/mixed-selected.csv" "$work/mixed-selected.report.json" "$ASTRA_JPL_EVIDENCE_DIR/"
fi

# Pinned full source replay; no EOP download or implicit refresh.
python scripts/test-jpl-eop-archive.py
full_status=0
bash scripts/replay-jpl-eop-full.sh "$work/full-eop" "$work/venv/bin/python" || full_status=$?
if [[ -n "${ASTRA_JPL_EVIDENCE_DIR:-}" && -d "$work/full-eop" ]]; then
  mkdir -p "$ASTRA_JPL_EVIDENCE_DIR/full-eop"
  cp "$work/full-eop/"* "$ASTRA_JPL_EVIDENCE_DIR/full-eop/"
fi
if [[ "$full_status" -ne 0 ]]; then
  exit "$full_status"
fi

# Earth orientation and geometric horizon; independent ERFA matrix and vector oracle.
(cd rust && cargo run --quiet --locked --release --example jpl_geometry_probe --features jpl-apparent-probe -- ../tests/fixtures/jpl-eop-selected.csv) > "$work/geometry-results.csv"
if [[ -n "${ASTRA_JPL_EVIDENCE_DIR:-}" ]]; then
  mkdir -p "$ASTRA_JPL_EVIDENCE_DIR"
  cp "$work/geometry-results.csv" "$ASTRA_JPL_EVIDENCE_DIR/"
fi
"$work/venv/bin/python" scripts/check-jpl-geometry.py "$work/eop-selected.csv" "$work/geometry-results.csv"

# Original IERS Fortran oracle for deterministic subdaily EOP deltas.
subdaily_status=0
bash scripts/probe-jpl-subdaily.sh "$work/subdaily" "$work/venv/bin/python" || subdaily_status=$?
if [[ -n "${ASTRA_JPL_EVIDENCE_DIR:-}" ]]; then
  mkdir -p "$ASTRA_JPL_EVIDENCE_DIR/subdaily"
  cp "$work/subdaily/"* "$ASTRA_JPL_EVIDENCE_DIR/subdaily/"
fi
if [[ "$subdaily_status" -ne 0 ]]; then
  exit "$subdaily_status"
fi

# Paired empirical C04 study, entirely offline with installed ERFA.
c04_status=0
"$work/venv/bin/python" -E scripts/check-jpl-c04.py "$work/c04" || c04_status=$?
if [[ -n "${ASTRA_JPL_EVIDENCE_DIR:-}" && -d "$work/c04" ]]; then
  mkdir -p "$ASTRA_JPL_EVIDENCE_DIR/c04"
  cp "$work/c04/"* "$ASTRA_JPL_EVIDENCE_DIR/c04/"
fi
if [[ "$c04_status" -ne 0 ]]; then
  exit "$c04_status"
fi

# Explicitly bracketed research events, not a calendar discovery API.
(cd rust && cargo run --quiet --locked --release --example jpl_event_probe --features jpl-apparent-probe -- "$work/de442s.bsp") > "$work/events.csv"
if [[ -n "${ASTRA_JPL_EVIDENCE_DIR:-}" ]]; then
  mkdir -p "$ASTRA_JPL_EVIDENCE_DIR"
  cp "$work/"*.csv "$work/eop-selected.provenance.json" "$ASTRA_JPL_EVIDENCE_DIR/"
fi
"$work/venv/bin/python" scripts/check-jpl-events.py "$work/de442s.bsp" "$work/events.csv"

# Independent transit-window search using generated synthetic natal longitudes.
"$work/venv/bin/python" scripts/check-jpl-transits.py generate "$work/de442s.bsp" "$work/transit-cases.csv"
(cd rust && cargo run --quiet --locked --release --example jpl_transit_probe --features jpl-apparent-probe -- "$work/de442s.bsp" "$work/transit-cases.csv") > "$work/transit-results.csv"
if [[ -n "${ASTRA_JPL_EVIDENCE_DIR:-}" ]]; then
  cp "$work/transit-"*.csv "$ASTRA_JPL_EVIDENCE_DIR/"
fi
"$work/venv/bin/python" scripts/check-jpl-transits.py validate "$work/de442s.bsp" "$work/transit-cases.csv" "$work/transit-results.csv"

# Research-only host resource measurements; no APK or device claim.
if [[ -n "${ASTRA_JPL_EVIDENCE_DIR:-}" ]]; then
  wc -c "$work/"*.bsp rust/target/wasm32-unknown-unknown/release/astra_core.wasm | tee "$ASTRA_JPL_EVIDENCE_DIR/sizes.txt"
  /usr/bin/time -v rust/target/release/examples/jpl_apparent_probe "$work/de442s.bsp" > /dev/null 2> "$ASTRA_JPL_EVIDENCE_DIR/native-resources.txt"
  cat "$ASTRA_JPL_EVIDENCE_DIR/native-resources.txt"
  if [[ "${ASTRA_JPL_REFRESH_HORIZONS:-0}" == 1 ]]; then
    "$work/venv/bin/python" scripts/check-jpl-horizons.py "$work/apparent.csv" "$ASTRA_JPL_EVIDENCE_DIR/horizons"
  fi
fi
