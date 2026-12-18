import importlib.util
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
spec=importlib.util.spec_from_file_location("packaged_backup",Path(__file__).resolve().parents[1]/"scripts/check-packaged-backup-rules.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class BackupRuleTests(unittest.TestCase):
    def fixtures(self):
        excludes="".join(f'<exclude domain="{d}" path="."/>' for d in sorted(m.DOMAINS))
        return ET.fromstring(f"<data-extraction-rules><cloud-backup>{excludes}</cloud-backup><device-transfer>{excludes}</device-transfer></data-extraction-rules>"),ET.fromstring(f"<full-backup-content>{excludes}</full-backup-content>")
    def resource_table(self):
        return """Package name=org.astra.publicapp.preview id=7f
  type xml id=0b entryCount=2
    resource 0x7f0b0000 xml/backup_rules
      () (file) res/xml/backup_rules.xml type=XML
    resource 0x7f0b0001 xml/data_extraction_rules
      () (file) res/xml/data_extraction_rules.xml type=XML
"""
    def test_resource_reference_numeric(self):
        self.assertEqual(m.resolve_reference("@ref/0x7f0b0000","backup_rules",self.resource_table()),"/res/xml/backup_rules.xml")
        self.assertEqual(m.resolve_reference("@ref/0x7f0b0001","data_extraction_rules",self.resource_table()),"/res/xml/data_extraction_rules.xml")
    def test_optimized_compiled_path(self):
        table=self.resource_table().replace("res/xml/data_extraction_rules.xml","res/4j.xml")
        self.assertEqual(m.resolve_reference("@ref/0x7f0b0001","data_extraction_rules",table),"/res/4j.xml")
    def test_reject_unsafe_compiled_path(self):
        table=self.resource_table().replace("res/xml/backup_rules.xml","res/../backup_rules.xml")
        with self.assertRaises(ValueError): m.resolve_reference("@ref/0x7f0b0000","backup_rules",table)
    def test_reject_swapped_reference(self):
        with self.assertRaises(ValueError): m.resolve_reference("@ref/0x7f0b0001","backup_rules",self.resource_table())
    def test_reject_alternate_configuration(self):
        table=self.resource_table().replace("type=XML\n    resource 0x7f0b0001","type=XML\n      (v31) (file) res/xml-v31/backup_rules.xml type=XML\n    resource 0x7f0b0001")
        with self.assertRaises(ValueError): m.resolve_reference("@ref/0x7f0b0000","backup_rules",table)
    def test_exact_exclusions(self):
        m.check_rules(*self.fixtures())
    def test_reject_missing_each_section(self):
        for index in range(3):
            a,b=self.fixtures()
            section=[a[0],a[1],b][index]
            section.remove(section[0])
            with self.assertRaises(ValueError): m.check_rules(a,b)
    def test_reject_changed_path(self):
        a,b=self.fixtures();a[1][0].set("path","cache")
        with self.assertRaises(ValueError): m.check_rules(a,b)
    def test_reject_include(self):
        a,b=self.fixtures();b[0].tag="include"
        with self.assertRaises(ValueError): m.check_rules(a,b)
    def test_reject_duplicate(self):
        a,b=self.fixtures();a[0][1].set("domain",a[0][0].get("domain"))
        with self.assertRaises(ValueError): m.check_rules(a,b)
    def test_reject_missing_d2d(self):
        a,b=self.fixtures();a.remove(a[1])
        with self.assertRaises(ValueError): m.check_rules(a,b)

if __name__=="__main__": unittest.main()
