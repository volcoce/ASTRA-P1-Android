"""Verify an APK against an independently supplied signer certificate SHA-256."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def fingerprint(value):
    clean = value.replace(':', '').lower()
    if not re.fullmatch(r'[0-9a-f]{64}', clean):
        raise ValueError('Expected SHA-256 certificate fingerprint')
    return clean


def signer_records(output):
    # Build-tools 37 uses scheme-specific labels; older releases number signers.
    records = []
    for line in output.splitlines():
        if 'certificate SHA-256 digest:' not in line:
            continue
        label, digest = line.split('certificate SHA-256 digest:', 1)
        label = label.strip()
        if label == 'Source Stamp Signer':
            continue
        if not re.fullmatch(r'Signer #\d+|V(?:1|2|3(?:\.[012])?|4) Signer(?: #\d+)?:(?:\s*\([^)]*\))?', label):
            raise ValueError('Unrecognized signer certificate label: ' + label)
        records.append((label, fingerprint(digest.strip())))
    return records


def check_output(output, expected, forbidden=None):
    expected = fingerprint(expected)
    if forbidden and expected == fingerprint(forbidden):
        raise ValueError('Production signer must not be the preview signer')
    records = signer_records(output)
    if not records:
        raise ValueError('No recognized APK signer certificate')
    if any(digest != expected for _, digest in records):
        raise ValueError('Signer certificate mismatch')
    labels = [label for label, _ in records]
    legacy = [label for label in labels if label.startswith('Signer #')]
    if legacy:
        if labels != ['Signer #1']:
            raise ValueError('Multiple or mixed-format APK signers')
    else:
        schemes = [label.split(' ', 1)[0] for label in labels]
        if len(set(schemes)) != len(schemes):
            raise ValueError('Multiple signers for a signature scheme')
        if any('Signer #' in label and not re.search(r'Signer #1:', label) for label in labels):
            raise ValueError('Multiple APK signers')
    if not re.search(r'^Verified using v2 scheme .*:\s*true\s*$', output, re.M):
        raise ValueError('APK Signature Scheme v2 verification missing')
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apksigner', type=Path)
    parser.add_argument('apk', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--expected-cert', required=True)
    parser.add_argument('--forbid-cert')
    args = parser.parse_args()
    report = {'apk': args.apk.name, 'status': 'fail'}
    try:
        report['apk_sha256'] = hashlib.sha256(args.apk.read_bytes()).hexdigest()
        result = subprocess.run([str(args.apksigner), 'verify', '--verbose', '--print-certs',
                                 '--min-sdk-version', '26', str(args.apk)],
                                check=True, capture_output=True, text=True)
        # Public certificate metadata, retained even on a parser/mismatch failure.
        report['expected_certificate_sha256'] = fingerprint(args.expected_cert)
        report['apksigner_output'] = result.stdout
        report['certificate_sha256'] = check_output(result.stdout, args.expected_cert, args.forbid_cert)
        report['status'] = 'pass'
        report['scope'] = 'signature and expected certificate; not release authorization'
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        report['error'] = str(error)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(report['status'] != 'pass')


if __name__ == '__main__':
    raise SystemExit(main())
