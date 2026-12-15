"""Offline archive integrity and failure-mode regressions; no network."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

if not __debug__:
    raise RuntimeError("Archive regression assertions must be enabled")

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/acquire-jpl-eop-full.sh"
SOURCE = ROOT / "tests/fixtures/jpl-eop-full/2026-12-10/finals2000A.all"
PIN = json.loads(SOURCE.with_name("source.json").read_text())
ENV = {key: value for key, value in os.environ.items() if key != "ASTRA_EOP_ARCHIVE"}

with tempfile.TemporaryDirectory() as directory:
    work = Path(directory)
    first, second = work / "first", work / "second"
    subprocess.run(["bash", str(SCRIPT), str(first)], env=ENV, check=True)
    subprocess.run(["bash", str(SCRIPT), str(second)],
                   env={**ENV, "ASTRA_EOP_ARCHIVE": str(SOURCE)}, check=True)
    for name in ("finals2000A.all", "eop-full.csv", "eop-full.provenance.json", "source.json"):
        assert (first / name).read_bytes() == (second / name).read_bytes(), name
    assert hashlib.sha256((first / "eop-full.csv").read_bytes()).hexdigest() == PIN["normalized_sha256"]
    tampered = work / "tampered.all"
    raw = bytearray(SOURCE.read_bytes())
    raw[100] ^= 1
    tampered.write_bytes(raw)
    oversized = work / "oversized.all"
    oversized.write_bytes(SOURCE.read_bytes() + b"x")
    for label, bad in (("tampered", tampered), ("missing", work / "absent.all"),
                       ("oversized", oversized), ("directory", work)):
        for optimize in ("", "1"):
            dest = work / f"{label}-{optimize}"
            failure = subprocess.run(["bash", str(SCRIPT), str(dest)],
                                     env={**ENV, "ASTRA_EOP_ARCHIVE": str(bad),
                                          "PYTHONOPTIMIZE": optimize},
                                     capture_output=True)
            assert failure.returncode != 0, (label, optimize)
            assert not dest.exists(), (label, optimize)
print("EOP offline archive: default/override byte identity, tampered/missing/oversized/non-file refusals, including optimized Python PASS")
