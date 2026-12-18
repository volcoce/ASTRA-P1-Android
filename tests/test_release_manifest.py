"""Synthetic decoded-manifest fixtures for the release security gate."""
from pathlib import Path
import runpy
import unittest
import xml.etree.ElementTree as ET

inspect = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                             'scripts/check-release-manifest.py'))['inspect']
BASE = '''<manifest xmlns:android="http://schemas.android.com/apk/res/android"
 package="org.astra.publicapp">
 <uses-permission android:name="android.permission.INTERNET" />
 <application android:allowBackup="false" android:usesCleartextTraffic="false"
 android:dataExtractionRules="@xml/data_extraction_rules" android:fullBackupContent="@xml/backup_rules">
 <activity android:name=".MainActivity" android:exported="true">
 <intent-filter><action android:name="android.intent.action.MAIN"/>
 <category android:name="android.intent.category.LAUNCHER"/></intent-filter>
 </activity></application></manifest>'''


class ReleaseManifestTest(unittest.TestCase):
    def failures(self, xml):
        return [c['control'] for c in inspect(xml) if c['status'] == 'fail']

    def test_baseline(self):
        self.assertEqual(self.failures(BASE), [])
        self.assertTrue(any(c['status'] == 'not tested' for c in inspect(BASE)))

    def test_preview_package(self):
        self.assertIn('release-package', self.failures(BASE.replace('org.astra.publicapp',
                                                                    'org.astra.publicapp.preview')))

    def test_unsafe_flags(self):
        for key in ('debuggable', 'testOnly'):
            with self.subTest(key=key):
                self.assertIn(key, self.failures(BASE.replace('<application ',
                                                              f'<application android:{key}="true" ')))
        for key in ('allowBackup', 'usesCleartextTraffic'):
            with self.subTest(key=key):
                self.assertIn(key, self.failures(BASE.replace(f'android:{key}="false"', '')))

    def test_missing_rules(self):
        for key, resource in (('dataExtractionRules', 'data_extraction_rules'),
                              ('fullBackupContent', 'backup_rules')):
            with self.subTest(key=key):
                self.assertIn(key + '-present', self.failures(BASE.replace(
                    f'android:{key}="@xml/{resource}"', '')))

    def test_exported_components(self):
        for kind in ('activity', 'activity-alias', 'service', 'receiver', 'provider'):
            with self.subTest(kind=kind):
                component = f'<{kind} android:name=".Unexpected" android:exported="true"/>'
                self.assertIn('component:org.astra.publicapp.Unexpected',
                              self.failures(BASE.replace('</application>', component + '</application>')))

    def test_filtered_component_without_export_flag(self):
        component = '<receiver android:name=".Unexpected"><intent-filter/></receiver>'
        self.assertTrue(self.failures(BASE.replace('</application>', component + '</application>')))

    def test_extra_permission(self):
        self.assertIn('permissions', self.failures(BASE.replace('<application ',
            '<uses-permission android:name="android.permission.CAMERA"/><application ')))

    def test_backup_source_domains(self):
        directory = Path(__file__).resolve().parents[1] / 'app/src/main/res/xml'
        domains = {'root', 'file', 'database', 'sharedpref', 'external',
                   'device_root', 'device_file', 'device_database', 'device_sharedpref'}
        modern = ET.parse(directory / 'data_extraction_rules.xml').getroot()
        self.assertEqual(modern.tag, 'data-extraction-rules')
        self.assertEqual([x.tag for x in modern], ['cloud-backup', 'device-transfer'])
        legacy = ET.parse(directory / 'backup_rules.xml').getroot()
        self.assertEqual(legacy.tag, 'full-backup-content')
        for section in (*modern, legacy):
            with self.subTest(section=section.tag):
                self.assertEqual(len(section), len(domains))
                self.assertEqual({x.get('domain') for x in section}, domains)
                self.assertTrue(all(x.tag == 'exclude' and x.get('path') == '.' for x in section))

    def test_invalid_xml(self):
        with self.assertRaises(ET.ParseError):
            inspect('<manifest>')


if __name__ == '__main__':
    unittest.main()
