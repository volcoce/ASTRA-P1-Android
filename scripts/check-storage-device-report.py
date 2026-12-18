"""Fail closed unless Android instrumentation reports a complete successful run."""
import sys
from pathlib import Path


def passed(report: str) -> bool:
    lines = report.splitlines()
    codes = [line for line in lines if line.startswith("INSTRUMENTATION_CODE:")]
    return (
        lines.count("ASTRA_STORAGE_DEVICE_PASS") == 1
        and codes == ["INSTRUMENTATION_CODE: -1"]
        and not any(
            "ASTRA_STORAGE_DEVICE_FAIL" in line
            or line.startswith(("INSTRUMENTATION_FAILED", "INSTRUMENTATION_ABORTED", "onError:"))
            for line in lines
        )
    )


if __name__ == "__main__":
    if len(sys.argv) != 2 or not passed(Path(sys.argv[1]).read_text(encoding="utf-8")):
        sys.exit("FAIL: incomplete or unsuccessful Android storage instrumentation")
    print("PASS: verified Android storage instrumentation result")
