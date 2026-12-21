"""Select an independently increasing bundle version for a published GUI release."""

import argparse
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path


def release_key(version):
    """Normalize the optional maintenance component for ordering and equality."""
    parts = tuple(map(int, version.split(".")))
    return parts + (0,) * (4 - len(parts))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("gui_version", nargs="?", default="")
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args(sys.argv[1:])
    version = args.gui_version
    if not version:
        with urllib.request.urlopen(
            "https://pypi.org/pypi/pycab-qt-nogpio/json", timeout=30
        ) as response:
            releases = json.load(response)["releases"]
        stable = [
            value
            for value, artifacts in releases.items()
            if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?", value)
            and any(not artifact.get("yanked") for artifact in artifacts)
        ]
        if not stable:
            raise SystemExit("No stable PyCab-Qt publication")
        version = max(stable, key=release_key)
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?", version):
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
    if current.get("gui_version") and release_key(
        current["gui_version"]
    ) == release_key(version):
        if not args.rebuild:
            print("already-built")
            return
        match = re.fullmatch(
            r"(v[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?)(?:-[1-9][0-9]*)?",
            current.get("flatpak_tag", ""),
        )
        if match is None:
            raise SystemExit(
                "A packaging rebuild requires a stable current Flatpak tag"
            )
        base = match.group(1)
        tags = subprocess.check_output(["git", "tag", "--list", base + "*"], text=True)
        revisions = [0]
        for tag in tags.splitlines():
            revision = re.fullmatch(re.escape(base) + r"-([1-9][0-9]*)", tag)
            if revision:
                revisions.append(int(revision.group(1)))
        print(version, f"{base}-{max(revisions) + 1}")
        return
    previous = current.get("gui_version")
    if previous and release_key(version) < release_key(previous):
        raise SystemExit("Refusing an out-of-order GUI downgrade")
    tags = subprocess.check_output(
        ["git", "tag", "--list", "v*"], text=True
    ).splitlines()
    numbers = [(2, 16, 7)]
    for tag in tags:
        match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?(?:-[1-9]\d*)?", tag)
        if match:
            numbers.append(
                tuple(int(value) for value in match.groups() if value is not None)
            )
    latest = max(
        numbers, key=lambda parts: (parts + (0,) * (4 - len(parts)), len(parts))
    )
    # Preserve the bundle stream width so older installed updaters can receive
    # four-part GUI packages inside a compatible three-part bridge bundle.
    candidate = release_key(version)[: len(latest)]
    if candidate > latest:
        bundle = candidate
    else:
        bundle = (*latest[:-1], latest[-1] + 1)
    print(version, "v" + ".".join(map(str, bundle)))


if __name__ == "__main__":
    main()
