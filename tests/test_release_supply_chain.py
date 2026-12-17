"""Synthetic fixtures; never use real signing keys or query the network here."""
from pathlib import Path
import json
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
audit = runpy.run_path(str(ROOT / 'scripts/release-dependency-audit.py'))
signature = runpy.run_path(str(ROOT / 'scripts/verify-apk-signature.py'))
CERT = 'a' * 64
OTHER = 'b' * 64
OUTPUT = 'Verified using v2 scheme (APK Signature Scheme v2): true\nSigner #1 certificate SHA-256 digest: ' + CERT + '\n'


class SupplyChainTest(unittest.TestCase):
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lock, maven = root / 'lock.json', root / 'maven.tsv'
            lock.write_text(json.dumps({'packages': {'': {},
                'node_modules/engine': {'version': '1.0'},
                'node_modules/dev': {'version': '2.0', 'dev': True}}}))
            maven.write_text('group:library\t3.0\n')
            packages = audit['inventory'](lock, maven)
            self.assertEqual(packages, [('Maven', 'group:library', '3.0'), ('npm', 'engine', '1.0')])
            self.assertEqual(audit['component'](packages[0])['purl'], 'pkg:maven/group/library@3.0')

    def test_scan_matches(self):
        packages = [('npm', 'engine', '1.0'), ('Maven', 'group:lib', '2.0')]
        def response(queries):
            self.assertEqual(queries[0]['version'], '1.0')
            return {'results': [{'vulns': [{'id': 'TEST-1'}]}, {}]}
        self.assertEqual(audit['scan'](packages, response),
                         [{'component': 'pkg:npm/engine@1.0', 'advisory_ids': ['TEST-1']}])

    def test_scan_rejects_incomplete_response(self):
        for result in ({'results': []}, {'results': [{'next_page_token': 'more'}]},
                       {'results': [{'error': 'unavailable'}]}):
            with self.subTest(result=result), self.assertRaises(ValueError):
                audit['scan']([('npm', 'engine', '1.0')], lambda _: result)

    def test_signature_expected(self):
        self.assertEqual(signature['check_output'](OUTPUT, CERT, OTHER), CERT)

    def test_signature_mismatch(self):
        with self.assertRaises(ValueError):
            signature['check_output'](OUTPUT, OTHER)

    def test_signature_forbidden_and_multiple(self):
        with self.assertRaises(ValueError):
            signature['check_output'](OUTPUT, CERT, CERT)
        with self.assertRaises(ValueError):
            signature['check_output'](OUTPUT + 'Signer #2 certificate SHA-256 digest: ' + OTHER + '\n', CERT)

    def test_scheme_specific_signer_format(self):
        modern = OUTPUT.replace('Signer #1 certificate', 'V2 Signer: certificate')
        self.assertEqual(signature['check_output'](modern, CERT, OTHER), CERT)
        both = modern + 'V3.0 Signer: certificate SHA-256 digest: ' + CERT + '\n'
        self.assertEqual(signature['check_output'](both, CERT, OTHER), CERT)
        with self.assertRaises(ValueError):
            signature['check_output'](both.replace('V3.0 Signer: certificate SHA-256 digest: ' + CERT,
                                                   'V3.0 Signer: certificate SHA-256 digest: ' + OTHER),
                                      CERT)
        with self.assertRaises(ValueError):
            signature['check_output'](modern + 'V2 Signer #2: certificate SHA-256 digest: ' + CERT, CERT)

    def test_unknown_signer_label_rejected(self):
        with self.assertRaises(ValueError):
            signature['check_output'](OUTPUT + 'Unknown Signer: certificate SHA-256 digest: ' + CERT, CERT)

    def test_signature_requires_v2(self):
        with self.assertRaises(ValueError):
            signature['check_output'](OUTPUT.replace(': true', ': false'), CERT)


if __name__ == '__main__':
    unittest.main()
