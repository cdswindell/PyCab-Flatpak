"""Select an independently increasing bundle version for a published GUI release."""

import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path


def main():
    version = sys.argv[1] if len(sys.argv) > 1 else ""
    if not version:
        with urllib.request.urlopen(
            "https://pypi.org/pypi/pycab-qt-nogpio/json", timeout=30
        ) as response:
            releases = json.load(response)["releases"]
        stable = [
            value
            for value, artifacts in releases.items()
            if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value)
            and any(not artifact.get("yanked") for artifact in artifacts)
        ]
        if not stable:
            raise SystemExit("No stable PyCab-Qt publication")
        version = max(stable, key=lambda value: tuple(map(int, value.split("."))))
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise SystemExit("Use a stable numeric PyCab-Qt version")
    current = json.loads(Path("release-inputs.json").read_text())
    # Both independently published variants must exist before creating a bundle.
    for package in ("pycab-qt", "pycab-qt-nogpio"):
        with urllib.request.urlopen(
            f"https://pypi.org/pypi/{package}/{version}/json", timeout=30
        ) as response:
            data = json.load(response)
        if not any(not artifact.get("yanked") for artifact in data["urls"]):
            raise SystemExit(f"No usable {package}=={version} artifacts")
    if current.get("gui_version") == version:
        print("already-built")
        return
    previous = current.get("gui_version")
    if previous and tuple(map(int, version.split("."))) < tuple(
        map(int, previous.split("."))
    ):
        raise SystemExit("Refusing an out-of-order GUI downgrade")
    tags = subprocess.check_output(
        ["git", "tag", "--list", "v*"], text=True
    ).splitlines()
    numbers = [(2, 16, 7)]
    for tag in tags:
        match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(?:-[1-9]\d*)?", tag)
        if match:
            numbers.append(tuple(map(int, match.groups())))
    major, minor, patch = max(numbers)
    # Match the GUI version when that advances the existing Flatpak stream.
    # Packaging-only rebuilds still advance independently.
    bundle = max(tuple(map(int, version.split("."))), (major, minor, patch + 1))
    print(version, "v" + ".".join(map(str, bundle)))


if __name__ == "__main__":
    main()
