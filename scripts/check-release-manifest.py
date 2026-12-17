"""Check the packaged Android release manifest; not a full security audit."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ANDROID = '{http://schemas.android.com/apk/res/android}'
PACKAGE = 'org.astra.publicapp'
LAUNCHER = PACKAGE + '.MainActivity'
INTERNAL_PERMISSION = PACKAGE + '.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION'
COMPONENTS = {'activity', 'activity-alias', 'service', 'receiver', 'provider'}


def name(value):
    if value.startswith('.'):
        return PACKAGE + value
    return value if '.' in value else PACKAGE + '.' + value


def inspect(xml):
    root = ET.fromstring(xml)
    app = root.find('application')
    if root.tag != 'manifest' or app is None:
        raise ValueError('Missing manifest/application')
    checks = []

    def record(control, passed, evidence):
        checks.append({'control': control, 'status': 'pass' if passed else 'fail',
                       'evidence': evidence})

    record('release-package', root.get('package') == PACKAGE, root.get('package'))
    for key in ('debuggable', 'testOnly'):
        value = app.get(ANDROID + key, 'false')
        record(key, value == 'false', value)
    for key in ('allowBackup', 'usesCleartextTraffic'):
        value = app.get(ANDROID + key)
        record(key, value == 'false', value)
    for key in ('dataExtractionRules', 'fullBackupContent'):
        rules = app.get(ANDROID + key)
        record(key + '-present', bool(rules and rules.startswith('@')), rules)
    declared = {p.get(ANDROID + 'name'): p.get(ANDROID + 'protectionLevel')
                for p in root.findall('permission')}
    requested = sorted({p.get(ANDROID + 'name', '') for p in root
                        if p.tag.startswith('uses-permission')})
    allowed = {'android.permission.INTERNET'}
    if declared.get(INTERNAL_PERMISSION) in ('signature', '0x2', '2', '0x00000002'):
        allowed.add(INTERNAL_PERMISSION)
    record('permissions', set(requested) <= allowed and
           set(declared) <= (allowed - {'android.permission.INTERNET'}),
           {'requested': requested, 'declared': declared})
    launchers = 0
    for component in app:
        if component.tag not in COMPONENTS:
            continue
        raw = component.get(ANDROID + 'name', '')
        full = name(raw)
        exported = component.get(ANDROID + 'exported')
        filters = component.findall('intent-filter')
        launcher = component.tag == 'activity' and full == LAUNCHER
        if launcher:
            launchers += 1
            main_filter = any(
                any(a.get(ANDROID + 'name') == 'android.intent.action.MAIN' for a in f.findall('action'))
                and any(c.get(ANDROID + 'name') == 'android.intent.category.LAUNCHER' for c in f.findall('category'))
                for f in filters)
            valid = exported == 'true' and main_filter and len(filters) == 1
        else:
            # Require explicit false for filtered components; absent is non-exported
            # for unfiltered components with the supported target SDK.
            valid = exported == 'false' or (exported is None and not filters)
        record('component:' + full, bool(raw) and valid,
               {'type': component.tag, 'exported': exported, 'intent_filters': len(filters)})
    record('single-launcher', launchers == 1, launchers)
    for control in ('backup-domain-coverage-and-device-transfer', 'effective-network-policy-and-redirects',
                    'webview-bridge-and-frame-isolation', 'production-signing', 'remaining-masvs-mastg-controls'):
        checks.append({'control': control, 'status': 'not tested', 'evidence': None})
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apkanalyzer', type=Path)
    parser.add_argument('apk', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    report = {'apk': args.apk.name, 'checks': []}
    try:
        report['apk_sha256'] = hashlib.sha256(args.apk.read_bytes()).hexdigest()
        xml = subprocess.run([str(args.apkanalyzer), 'manifest', 'print', str(args.apk)],
                             check=True, capture_output=True, text=True).stdout
        report['checks'] = inspect(xml)
    except (OSError, ValueError, ET.ParseError, subprocess.SubprocessError) as error:
        report['error'] = str(error)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2, sort_keys=True))
    return int('error' in report or any(c['status'] == 'fail' for c in report['checks']))


if __name__ == '__main__':
    raise SystemExit(main())
