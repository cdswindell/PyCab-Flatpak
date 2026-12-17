"""Reject legacy payloads and inconsistent independent release identities."""

import json
import re
from pathlib import Path


def validate(root=Path(".")):
    lines = (root / "requirements-lock.txt").read_text().splitlines()
    pins = dict(
        line.split("==", 1)
        for line in lines
        if line and not line.startswith("#") and "==" in line
    )
    for name in ("pycab-qt-nogpio", "pytrain-ogr-nogpio"):
        if name not in pins:
            raise ValueError(f"Missing {name}; regenerate the Qt lock before building")
    for name in (
        "pytrain-ogr",
        "pytrain-ogr-deck",
        "pycab-qt",
        "gpiozero",
        "guizero",
        "rpi-lgpio",
        "spidev",
    ):
        if name in pins:
            raise ValueError(f"Unexpected overlapping or hardware package: {name}")
    inputs = json.loads((root / "release-inputs.json").read_text())
    if (
        pins["pycab-qt-nogpio"] != inputs["gui_version"]
        or pins["pytrain-ogr-nogpio"] != inputs["core_version"]
    ):
        raise ValueError("Release metadata and lock disagree")
    tag = inputs["flatpak_tag"]
    match = re.fullmatch(
        r"v(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?(?:-[1-9]\d*)?(?:-dev\.[1-9]\d*)?", tag
    )
    if match is None or tuple(int(value or 0) for value in match.groups()) <= (
        2,
        16,
        7,
        0,
    ):
        raise ValueError("The new Flatpak bundle must be newer than v2.16.7")
    return inputs


if __name__ == "__main__":
    validate()
