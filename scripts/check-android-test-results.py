"""Fail CI when native JVM unit test reports are absent, empty, or unsuccessful."""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET


def verify(directory):
    reports = sorted(directory.glob("TEST-*.xml"))
    if not reports:
        raise ValueError("No native Android unit test XML reports found")
    executed = 0
    for report in reports:
        root = ET.parse(report).getroot()
        for case in root.iter("testcase"):
            if case.find("failure") is not None or case.find("error") is not None:
                raise ValueError(f"Unsuccessful native test: {case.get('name')}")
            if case.find("skipped") is None:
                executed += 1
    if not executed:
        raise ValueError("No native Android unit tests executed")
    return executed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        count = verify(args.directory)
    except (ValueError, OSError, ET.ParseError) as error:
        parser.exit(1, f"ERROR: {error}\n")
    print(f"Native Android unit tests executed: {count}")
