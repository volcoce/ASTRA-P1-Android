#!/usr/bin/env python3
"""Fail closed unless Google's live Device Run catalog identifies a real physical Android phone."""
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

    # Current DDP protobuf returns name=projects/.../devices/ID, not id.
    def matches(d):
        return isinstance(d, dict) and (
            d.get("id") == device_id or
            (isinstance(d.get("name"), str)
             and d["name"].rsplit("/", 1)[-1] == device_id))
    matching = [d for d in devices if matches(d)]
    if len(matching) != 1:
        raise ValueError("Requested model absent or ambiguous in live device catalog")
    device = matching[0]
    # hardwareType is distinct from formFactor (PHONE/TABLET); never use
    # formFactor as evidence that a device is not virtual.
    hardware = device.get("hardwareType", device.get("hardware_type"))
    if not isinstance(hardware, str) or hardware.upper() != "PHYSICAL":
        raise ValueError("Device is virtual or physical hardware not proven")
    platform = device.get("platform")
    if not isinstance(platform, str) or platform.upper() != "ANDROID":
        raise ValueError("Not a verified Android device")
    form = device.get("formFactor", device.get("form_factor"))
    if not isinstance(form, str) or form.upper() != "PHONE":
        raise ValueError("Not a verified physical Android phone")

    products = device.get("supportedProducts", device.get("supported_products"))
    if not isinstance(products, list):
        raise ValueError("Device automation support unverified")
    names = []
    for item in products:
        if isinstance(item, dict):
            names.append(item.get("product", ""))
        else:
            raise ValueError("Unexpected device product catalog format")
    if "AUTOMATION" not in [str(p).upper() for p in names]:
        raise ValueError("Device does not advertise automation testing")
    if device.get("accessDeniedReasons", device.get("access_denied_reasons")):
        raise ValueError("Device access restricted for this Google Cloud project")

    return {"id": device_id, "hardwareType": "PHYSICAL",
            "formFactor": "PHONE", "platform": "ANDROID",
            "products": ["Automation"], "model": device.get("displayName"),
            "osVersion": device.get("osVersion", device.get("os_version"))}


if __name__ == "__main__":
    try:
        if len(sys.argv) != 3:
            raise ValueError("Usage: check-physical-device-catalog.py devices.json DEVICE_ID")
        selection = select(json.loads(Path(sys.argv[1]).read_text()), sys.argv[2])
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print("Physical device selection refused: " + str(error), file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps(selection, sort_keys=True))
