"""Security regressions for fail-closed Google Device Run physical selection."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "catalog", Path(__file__).resolve().parents[1] /
    "scripts/check-physical-device-catalog.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class DeviceCatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog = [
            {"id": "pixel-physical-35", "form": "PHYSICAL",
             "products": ["Automation", "Streaming"], "model": "Pixel",
             "osVersion": "35"},
            {"id": "pixel-virtual-35", "form": "VIRTUAL",
             "products": ["Automation"], "osVersion": "35"},
            {"id": "stream-only-35", "form": "PHYSICAL",
             "products": ["Streaming"]},
        ]

    def test_select_known_physical_automation_device(self):
        result = mod.select(self.catalog, "pixel-physical-35")
        self.assertEqual(result["form"], "PHYSICAL")
        self.assertEqual(result["id"], "pixel-physical-35")
        self.assertEqual(result["os_version"], "35")

    def test_string_products_and_wrapped_list(self):
        wrapped = {"devices": [{"id": "p-35", "form": "PHYSICAL",
                               "products": "Automation, Streaming"}]}
        self.assertEqual(mod.select(wrapped, "p-35")["id"], "p-35")

    def test_virtual_device_rejected(self):
        with self.assertRaisesRegex(ValueError, "virtual"):
            mod.select(self.catalog, "pixel-virtual-35")

    def test_unknown_device_rejected(self):
        with self.assertRaisesRegex(ValueError, "absent"):
            mod.select(self.catalog, "not-in-list")

    def test_streaming_only_rejected(self):
        with self.assertRaisesRegex(ValueError, "automation"):
            mod.select(self.catalog, "stream-only-35")

    def test_malformed_catalog_rejected(self):
        with self.assertRaisesRegex(ValueError, "format"):
            mod.select({"error": "unauthorized"}, "pixel-physical-35")

    def test_ambiguous_device_rejected(self):
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            mod.select(self.catalog + [self.catalog[0]], "pixel-physical-35")

    def test_missing_form_rejected(self):
        with self.assertRaisesRegex(ValueError, "status"):
            mod.select([{"id": "p-35", "products": ["Automation"]}], "p-35")

    def test_traversal_rejected(self):
        with self.assertRaisesRegex(ValueError, "ID"):
            mod.select(self.catalog, "../pixel-physical-35")


if __name__ == "__main__":
    unittest.main()
