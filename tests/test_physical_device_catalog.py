"""Security regressions for fail-closed Google Device Run physical selection."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "catalog", Path(__file__).resolve().parents[1] /
    "scripts/check-physical-device-catalog.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def device(device_id, hardware="PHYSICAL", products=None, platform="ANDROID", form="PHONE"):
    return {"name": "projects/fixture/locations/global/devices/" + device_id,
            "hardwareType": hardware, "formFactor": form, "platform": platform,
            "supportedProducts": ([{"product": "AUTOMATION"}] if products is None else products),
            "displayName": "Synthetic phone", "osVersion": "35",
            "accessDeniedReasons": []}


class DeviceCatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog = [
            device("pixel-physical-35"),
            device("pixel-virtual-35", hardware="VIRTUAL"),
            device("stream-only-35", products=[{"product": "DEVICE_STREAMING"}]),
        ]

    def test_select_known_physical_automation_device(self):
        result = mod.select(self.catalog, "pixel-physical-35")
        self.assertEqual(result["hardwareType"], "PHYSICAL")
        self.assertEqual(result["id"], "pixel-physical-35")
        self.assertEqual(result["osVersion"], "35")

    def test_wrapped_catalog(self):
        wrapped = {"devices": [device("samsung-35")]}
        self.assertEqual(mod.select(wrapped, "samsung-35")["id"], "samsung-35")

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

    def test_missing_hardware_type_rejected(self):
        x=device("p-35")
        del x["hardwareType"]
        with self.assertRaisesRegex(ValueError, "hardware"):
            mod.select([x], "p-35")

    def test_iphone_rejected(self):
        with self.assertRaisesRegex(ValueError, "Android"):
            mod.select([device("iphone-35", platform="IOS")], "iphone-35")

    def test_tablet_rejected(self):
        with self.assertRaisesRegex(ValueError, "phone"):
            mod.select([device("tablet-35", form="TABLET")], "tablet-35")

    def test_access_denied_rejected(self):
        x=device("private-35")
        x["accessDeniedReasons"]=["EULA_NOT_ACCEPTED"]
        with self.assertRaisesRegex(ValueError, "restricted"):
            mod.select([x], "private-35")

    def test_traversal_rejected(self):
        with self.assertRaisesRegex(ValueError, "ID"):
            mod.select(self.catalog, "../pixel-physical-35")


if __name__ == "__main__":
    unittest.main()
