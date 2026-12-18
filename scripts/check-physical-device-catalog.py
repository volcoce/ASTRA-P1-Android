#!/usr/bin/env python3
"""Fail closed unless Google's live Device Run catalog identifies a real physical test device."""
import json
from pathlib import Path
import re
import sys


def select(catalog, device_id):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{1,100}", device_id):
        raise ValueError("Invalid device ID")
    devices = catalog if isinstance(catalog, list) else (
        catalog.get("devices") if isinstance(catalog, dict) else None)
    if not isinstance(devices, list):
        raise ValueError("Unrecognized device catalog format")
    matching = [d for d in devices if isinstance(d, dict) and d.get("id") == device_id]
    if len(matching) != 1:
        raise ValueError("Requested model absent or ambiguous in live device catalog")
    device = matching[0]
    form = device.get("form")
    products = device.get("products")
    if not isinstance(form, str) or form.upper() != "PHYSICAL":
        raise ValueError("Device is virtual or physical status not proven")
    if isinstance(products, str):
        entries = [p.strip() for p in re.split(r"[,;]", products)]
    elif isinstance(products, list) and all(isinstance(p, str) for p in products):
        entries = products
    else:
        raise ValueError("Device automation support unverified")
    if "AUTOMATION" not in [p.upper() for p in entries]:
        raise ValueError("Device does not advertise automation testing")
    return {"id": device_id, "form": "PHYSICAL", "products": ["Automation"],
            "model": device.get("model"), "os_version": device.get("osVersion",
            device.get("os_version"))}


if __name__ == "__main__":
    try:
        if len(sys.argv) != 3:
            raise ValueError("Usage: check-physical-device-catalog.py devices.json DEVICE_ID")
        selection = select(json.loads(Path(sys.argv[1]).read_text()), sys.argv[2])
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print("Physical device selection refused: " + str(error), file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps(selection, sort_keys=True))
