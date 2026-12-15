#!/usr/bin/env python3
"""Verify the packaged Android assets against their runtime manifest and source bytes."""
import argparse
from pathlib import Path
import re
from zipfile import ZipFile


def verify(apk, manifest, source_dir):
    names = manifest.read_text(encoding='utf-8').splitlines()
    if not names or len(names) != len(set(names)) or any(
        not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', name) for name in names
    ):
        raise ValueError('Invalid runtime asset manifest')
    expected = {'assets/' + name for name in names}
    with ZipFile(apk) as archive:
        entries = [item for item in archive.infolist()
                   if item.filename.startswith('assets/') and not item.is_dir()]
        actual = {item.filename for item in entries}
        if len(entries) != len(actual):
            raise ValueError('Duplicate APK asset entries')
        if actual != expected:
            raise ValueError(f'Missing assets: {sorted(expected - actual)}; '
                             f'unexpected assets: {sorted(actual - expected)}')
        for name in names:
            source = (source_dir / name).read_bytes()
            if not source or archive.read('assets/' + name) != source:
                raise ValueError(f'Empty or modified runtime asset: {name}')
        return len(entries), sum(item.file_size for item in entries), sum(
            item.compress_size for item in entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('source_dir', type=Path)
    args = parser.parse_args()
    count, size, compressed = verify(args.apk, args.manifest, args.source_dir)
    print(f'PASS: {count} runtime assets, {size} bytes, {compressed} compressed bytes; '
          f'APK: {args.apk.stat().st_size} bytes')


if __name__ == '__main__':
    main()
