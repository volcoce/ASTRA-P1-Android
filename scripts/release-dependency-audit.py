"""Generate a scoped CycloneDX inventory and query OSV for exact versions."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.parse import quote
from urllib.request import Request, urlopen

OSV = 'https://api.osv.dev/v1/querybatch'


def inventory(lock, maven):
    packages = json.loads(lock.read_text(encoding='utf-8'))['packages']
    runtime = set()
    for path, entry in packages.items():
        if not path or entry.get('dev'):
            continue
        if not path.startswith('node_modules/') or entry.get('link') or not entry.get('version'):
            raise ValueError('Unresolved or unsupported npm runtime entry: ' + path)
        name = entry.get('name') or path.rsplit('node_modules/', 1)[-1]
        runtime.add(('npm', name, entry['version']))
    android = set()
    for line in maven.read_text(encoding='utf-8').splitlines():
        name, version = line.split('\t')
        if name.count(':') != 1 or not all(name.split(':')) or not version:
            raise ValueError('Malformed Maven dependency')
        android.add(('Maven', name, version))
    if not runtime or not android:
        raise ValueError('Incomplete runtime inventory')
    return sorted(runtime | android)


def component(package):
    ecosystem, name, version = package
    if ecosystem == 'Maven':
        group, artifact = name.split(':')
        purl = f'pkg:maven/{quote(group, safe="")}/{quote(artifact, safe="")}@{quote(version, safe="")}'
        result = {'group': group, 'name': artifact}
    else:
        purl = 'pkg:npm/' + quote(name, safe='/') + '@' + quote(version, safe='')
        result = {'name': name}
    return {**result, 'type': 'library', 'version': version, 'purl': purl, 'bom-ref': purl}


def query_batch(queries):
    request = Request(OSV, data=json.dumps({'queries': queries}).encode(),
                      headers={'Content-Type': 'application/json'}, method='POST')
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def scan(packages, query=query_batch):
    findings = []
    for offset in range(0, len(packages), 100):
        batch = packages[offset:offset + 100]
        queries = [{'package': {'ecosystem': ecosystem, 'name': name}, 'version': version}
                   for ecosystem, name, version in batch]
        results = query(queries).get('results')
        if not isinstance(results, list) or len(results) != len(batch):
            raise ValueError('Incomplete OSV response')
        for package, result in zip(batch, results):
            if not isinstance(result, dict) or result.get('next_page_token') or result.get('error'):
                raise ValueError('OSV result incomplete or paginated')
            vulns = result.get('vulns', [])
            if not isinstance(vulns, list):
                raise ValueError('Malformed vulnerability list')
            ids = sorted({v['id'] for v in vulns})
            if ids:
                findings.append({'component': component(package)['purl'], 'advisory_ids': ids})
    return findings


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('npm_lock', type=Path)
    parser.add_argument('maven_tsv', type=Path)
    parser.add_argument('apk', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    evidence = {'source': OSV, 'status': 'not tested',
                'scope': 'Resolved Android release classpath and npm runtime lock; not a bytecode inventory',
                'excluded': ['build/test dependencies', 'inactive Rust research', 'OS and WebView provider']}
    try:
        packages = inventory(args.npm_lock, args.maven_tsv)
        timestamp = datetime.now(timezone.utc).isoformat()
        digest = hashlib.sha256(args.apk.read_bytes()).hexdigest()
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
        evidence.update({'timestamp': timestamp, 'apk_sha256': digest, 'revision': revision,
                         'component_count': len(packages)})
        bom = {'bomFormat': 'CycloneDX', 'specVersion': '1.5', 'version': 1,
               'metadata': {'timestamp': timestamp, 'component': {
                   'type': 'application', 'name': 'ASTRA Android unsigned release',
                   'version': revision, 'hashes': [{'alg': 'SHA-256', 'content': digest}]}},
               'components': [component(p) for p in packages]}
        write_json(args.out / 'release-sbom.cdx.json', bom)
        findings = scan(packages)
        evidence.update({'status': 'review required' if findings else 'no known matches',
                         'matches': findings, 'matched_components': len(findings)})
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as error:
        evidence.update({'status': 'not tested', 'error': type(error).__name__ + ': ' + str(error)})
    write_json(args.out / 'release-advisories.json', evidence)
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return int(evidence['status'] == 'not tested')


if __name__ == '__main__':
    raise SystemExit(main())
