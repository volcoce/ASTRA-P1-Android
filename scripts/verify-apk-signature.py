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


def check_output(output, expected, forbidden=None):
    certs = re.findall(r'^Signer #\d+ certificate SHA-256 digest:\s*([0-9a-fA-F:]+)\s*$', output, re.M)
    actual = [fingerprint(value) for value in certs]
    expected = fingerprint(expected)
    if forbidden and expected == fingerprint(forbidden):
        raise ValueError('Production signer must not be the preview signer')
    if actual != [expected]:
        raise ValueError('Signer mismatch or multiple signers')
    if not re.search(r'^Verified using v2 scheme .*:\s*true\s*$', output, re.M):
        raise ValueError('APK Signature Scheme v2 verification missing')
    return actual[0]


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
