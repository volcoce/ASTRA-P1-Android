"""Offline importer regression and byte-reproduction checks."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/"scripts/import-jpl-eop.py"
FIXTURE=ROOT/"tests/fixtures/jpl-eop-selected.finals"
CSV=FIXTURE.with_suffix(".csv")
MANIFEST=FIXTURE.with_suffix(".provenance.json")
VERSION="iers-usno-2026-12-15-selected-v1"
SOURCE="USNO finals2000A.all and finals2000A.daily selected rows"
spec=importlib.util.spec_from_file_location("eop_import",SCRIPT)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
raw=FIXTURE.read_bytes()
lines=raw.splitlines()
first=lines[0]

def change(a,b,value):
    return first[:a]+value+first[b:]+b"\n"

bad={
    "garbage":raw+b"garbage\n",
    "calendar mismatch":change(0,6,b"161229"),
    "optional without primary":first[:16]+b" "*62+first[78:]+b"\n",
    "duplicate":raw+lines[-1]+b"\n",
    "unordered":b"\n".join(reversed(lines))+b"\n",
    "nonfinite":change(18,27,b"      NaN"),
    "negative error":change(27,36,b"-0.000001"),
    "missing primary":change(18,27,b"         "),
    "invalid flag":change(16,17,b"X"),
    "out of range":change(18,27,b"99.000000"),
    "duplicate placeholder":raw+lines[-1][:15]+b"\n",
}
for label,data in bad.items():
    try:
        module.normalize(data,VERSION)
    except ValueError:
        pass
    else:
        raise AssertionError(f"accepted malformed input: {label}")
# A genuine date-only row for the next day is a gap, not invented data.
assert module.normalize(raw+b"27 1 2 61407.00\n",VERSION)==CSV.read_bytes()
with tempfile.TemporaryDirectory() as tmp:
    for folder in ("first","second"):
        output=Path(tmp)/folder/"eop-selected.csv"
        output.parent.mkdir()
        subprocess.run([sys.executable,str(SCRIPT),str(FIXTURE),str(output),
                        "--version",VERSION,"--source",SOURCE],check=True)
        assert output.read_bytes()==CSV.read_bytes()
        assert output.with_suffix(".provenance.json").read_bytes()==MANIFEST.read_bytes()
manifest=json.loads(MANIFEST.read_text())
assert manifest["raw_sha256"]==hashlib.sha256(raw).hexdigest()
assert manifest["normalized_sha256"]==hashlib.sha256(CSV.read_bytes()).hexdigest()
assert manifest["rows"]==len(lines)==13
print(f"EOP importer: 2 byte-identical imports, 13 source rows, {len(bad)} malformed inputs rejected, date-only gap PASS")
