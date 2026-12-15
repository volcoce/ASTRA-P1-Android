"""Synthetic ZIP fixtures for the Android runtime asset gate."""
from pathlib import Path
import runpy
import tempfile
import unittest
import warnings
from zipfile import ZipFile

verify = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                            'scripts/check-apk-assets.py'))['verify']


class ApkAssetsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest = self.root / 'runtime-assets.txt'
        self.manifest.write_text('index.html\nastra.bundle.css\n', encoding='utf-8')
        self.source = self.root / 'source'
        self.source.mkdir()
        (self.source / 'index.html').write_bytes(b'html')
        (self.source / 'astra.bundle.css').write_bytes(b'css')
        self.apk = self.root / 'test.apk'
        self.entries = [('assets/index.html', b'html'), ('assets/astra.bundle.css', b'css')]

    def check(self, entries):
        with ZipFile(self.apk, 'w') as archive:
            for name, data in entries:
                archive.writestr(name, data)
        return verify(self.apk, self.manifest, self.source)

    def test_exact_assets(self):
        self.assertEqual(self.check(self.entries + [('classes.dex', b'dex')]), (2, 7, 7))

    def test_extra_css(self):
        with self.assertRaisesRegex(ValueError, 'unexpected assets'):
            self.check(self.entries + [('assets/style.css', b'source')])

    def test_missing_asset(self):
        with self.assertRaisesRegex(ValueError, 'Missing assets'):
            self.check(self.entries[:1])

    def test_changed_bytes(self):
        with self.assertRaisesRegex(ValueError, 'modified runtime asset'):
            self.check([self.entries[0], ('assets/astra.bundle.css', b'old')])

    def test_duplicate_entry(self):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            with self.assertRaisesRegex(ValueError, 'Duplicate APK asset'):
                self.check(self.entries + self.entries[:1])

    def test_invalid_manifest(self):
        self.manifest.write_text('../style.css\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Invalid runtime asset manifest'):
            self.check(self.entries)


if __name__ == '__main__':
    unittest.main()
