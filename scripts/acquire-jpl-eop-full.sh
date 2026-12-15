#!/usr/bin/env bash
# Replay a pinned upstream source locally; no network or implicit refresh.
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
dest="${1:?output directory required}"
archive="${ASTRA_EOP_ARCHIVE:-$root/tests/fixtures/jpl-eop-full/2026-12-10/finals2000A.all}"
manifest="$root/tests/fixtures/jpl-eop-full/2026-12-10/source.json"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
raw="$work/finals2000A.all"
cp -- "$archive" "$raw"
python - "$manifest" "$raw" <<'PY'
import hashlib
import json
from pathlib import Path
import sys
pin = json.loads(Path(sys.argv[1]).read_text())
raw = Path(sys.argv[2]).read_bytes()
assert len(raw) == pin["raw_bytes"], "raw length mismatch"
assert hashlib.sha256(raw).hexdigest() == pin["raw_sha256"], "raw SHA-256 mismatch"
assert hashlib.sha512(raw).hexdigest() == pin["raw_sha512"], "raw SHA-512 mismatch"
blob = b"blob " + str(len(raw)).encode() + b"\0" + raw
assert hashlib.sha1(blob).hexdigest() == pin["raw_git_blob"], "Git blob mismatch"
print("Pinned raw EOP archive: byte length, SHA-256, SHA-512 and Git blob PASS")
PY
version=iers-usno-2026-12-10-full-v1
url=https://maia.usno.navy.mil/ser7/finals2000A.all
for name in eop-full eop-repeat; do
  python "$root/scripts/import-jpl-eop.py" "$raw" "$work/$name.csv" --version "$version" --source "$url"
done
cmp "$work/eop-full.csv" "$work/eop-repeat.csv"
cmp "$work/eop-full.provenance.json" "$work/eop-repeat.provenance.json"
python - "$manifest" "$work/eop-full.csv" <<'PY'
import hashlib
import json
from pathlib import Path
import sys
pin = json.loads(Path(sys.argv[1]).read_text())
csv = Path(sys.argv[2])
data = csv.read_bytes()
assert len(data) == pin["normalized_bytes"], "normalized length mismatch"
assert hashlib.sha256(data).hexdigest() == pin["normalized_sha256"], "normalized SHA-256 mismatch"
assert len(data.splitlines()) - 1 == pin["populated_rows"], "normalized row count mismatch"
assert json.loads(csv.with_suffix(".provenance.json").read_text()) == {
    "schema": "astra-eop-v1",
    "version": pin["version"],
    "source": pin["source"],
    "raw_sha256": pin["raw_sha256"],
    "normalized_sha256": pin["normalized_sha256"],
    "rows": pin["populated_rows"],
}, "normalized provenance mismatch"
print("Offline double import and pinned normalized snapshot: PASS")
PY
mkdir -p -- "$dest"
cp -- "$raw" "$work/eop-full.csv" "$work/eop-full.provenance.json" "$manifest" "$dest/"
