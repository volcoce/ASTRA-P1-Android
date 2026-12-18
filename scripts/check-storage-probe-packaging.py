#!/usr/bin/env python3
"""Verify the isolated crash probe is not packaged into ordinary app APKs."""
import argparse
import re
import zipfile


MARKERS = (b"__astraStorageProbe", b"boundary-first-write", b"boundary-native-commit")


def check(path, isolated):
    with zipfile.ZipFile(path) as apk:
        dex = [name for name in apk.namelist() if re.fullmatch(r"classes(?:[0-9]+)?\.dex", name)]
        if not dex:
            raise ValueError("APK contains no DEX")
        present = {marker for name in dex for marker in MARKERS if marker in apk.read(name)}
        expected = set(MARKERS) if isolated else set()
        if present != expected:
            raise ValueError(f"Unexpected storage probe markers in {path}: {present!r}")
        if b"__astraStorageProbe" in apk.read("assets/local-state.js"):
            raise ValueError("Packaged JS must remain uninstrumented")
    print(f"PASS: storage probe packaging ({'isolated' if isolated else 'ordinary'})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk")
    parser.add_argument("--isolated", action="store_true")
    args = parser.parse_args()
    check(args.apk, args.isolated)
