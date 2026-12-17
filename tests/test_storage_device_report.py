"""Synthetic fixtures for the raw instrumentation evidence gate."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "report", Path(__file__).resolve().parents[1] / "scripts/check-storage-device-report.py"
)
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)

PASS = "INSTRUMENTATION_RESULT: stream=\nASTRA_STORAGE_DEVICE_PASS\n\nINSTRUMENTATION_CODE: -1\n"


class StorageDeviceReportTest(unittest.TestCase):
    def test_complete_raw_result(self):
        self.assertTrue(report.passed(PASS))
        self.assertTrue(report.passed(PASS.replace("\n", "\r\n")))

    def test_missing_code_or_marker(self):
        self.assertFalse(report.passed("ASTRA_STORAGE_DEVICE_PASS\n"))
        self.assertFalse(report.passed("INSTRUMENTATION_CODE: -1\n"))

    def test_non_success_result_code(self):
        self.assertFalse(report.passed(PASS.replace("-1", "0")))
        self.assertFalse(report.passed(PASS.replace("-1", "-10")))

    def test_duplicate_or_conflicting_results(self):
        self.assertFalse(report.passed(PASS + PASS))
        self.assertFalse(report.passed(PASS + "INSTRUMENTATION_CODE: 0\n"))

    def test_errors_never_pass(self):
        for error in ("ASTRA_STORAGE_DEVICE_FAIL", "INSTRUMENTATION_FAILED: reason",
                      "INSTRUMENTATION_ABORTED: reason", "onError: commandError=true"):
            self.assertFalse(report.passed(PASS + error + "\n"))


if __name__ == "__main__":
    unittest.main()
