#!/usr/bin/env bash
# Explicit research-only acquisition of a pinned weekly IERS/USNO snapshot.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
dest="${1:?output directory required}"
mkdir -p "$dest"
url=https://maia.usno.navy.mil/ser7/finals2000A.all
sha=583bae556bf098158e66e775b888dbd4560ba09424e070d42097f79c810b3f9eb4c6be3703d6da29c909ee2037138b5c828d015b9468f2c962a1c58d9f27c60d
raw="$dest/finals2000A.all"
# Optional archived copy must pass the same pinned upstream digest.
if [[ -n "${ASTRA_EOP_ARCHIVE:-}" ]]; then
  cp -- "$ASTRA_EOP_ARCHIVE" "$raw"
else
  curl --fail --location --retry 2 --connect-timeout 15 --max-time 120 --max-filesize 8000000 \
    "$url" --output "$raw"
fi
printf '%s  %s\n' "$sha" "$raw" | sha512sum --check
version=iers-usno-2026-12-10-full-v1
python scripts/import-jpl-eop.py "$raw" "$dest/eop-full.csv" --version "$version" --source "$url"
python scripts/import-jpl-eop.py "$raw" "$dest/eop-repeat.csv" --version "$version" --source "$url"
cmp "$dest/eop-full.csv" "$dest/eop-repeat.csv"
cmp "$dest/eop-full.provenance.json" "$dest/eop-repeat.provenance.json"
rm -- "$dest/eop-repeat.csv" "$dest/eop-repeat.provenance.json"
sha256sum "$raw" "$dest/eop-full.csv"
wc -c "$raw" "$dest/eop-full.csv"
