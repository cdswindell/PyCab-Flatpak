"""Resolve published packages or both development wheels on the Flatpak target."""

import argparse
import json
import platform
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit


def requested_requirements(gui_version, flatpak_tag, wheels=None):
    """Keep published releases stable and bind development to both source wheels."""
    if wheels is None:
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?", gui_version):
            raise ValueError("Use a stable numeric GUI version for published packages")
        if "-dev." in flatpak_tag:
            raise ValueError("Development bundles require both source wheels")
        return [f"pycab-qt-nogpio[voice]=={gui_version}"], {}
    # Production resolution remains standard-library-only. The development workflow
    # installs build tools, including packaging, before resolving source wheels.
    from packaging.utils import parse_wheel_filename
    from packaging.version import Version

    if not re.fullmatch(
        r"v[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?-dev\.[1-9][0-9]*", flatpak_tag
    ):
        raise ValueError("Source wheels require a distinct development bundle tag")
    requested = Version(gui_version)
    paths = sorted(wheels.glob("*.whl"))
    expected = {"pycab-qt-nogpio", "pytrain-ogr-nogpio"}
    versions = {}
    for path in paths:
        name, version, _, _ = parse_wheel_filename(path.name)
        if name not in expected or name in versions:
            raise ValueError(
                "Development builds require exactly one GUI and one core wheel"
            )
        versions[name] = str(version)
    if set(versions) != expected:
        raise ValueError(
            "Development builds require exactly one GUI and one core wheel"
        )
    if Version(versions["pycab-qt-nogpio"]) != requested:
        raise ValueError("The GUI source wheel does not match the requested version")
    requirements = [
        f"pycab-qt-nogpio[voice] @ {path.resolve().as_uri()}"
        if path.name.startswith("pycab_qt_nogpio-")
        else str(path.resolve())
        for path in paths
    ]
    return requirements, versions


def validate_gui_voice(distribution, sdk_version=None):
    """Reject an old host before a release lock or tag can be written."""
    from packaging.requirements import Requirement
    from packaging.version import Version

    if "voice" not in (distribution.metadata.get_all("Provides-Extra") or []):
        raise ValueError("The selected GUI does not provide the voice extra")
    candidates = [Requirement(value) for value in distribution.requires or []]
    bindings = [
        requirement
        for requirement in candidates
        if requirement.name.lower().replace("_", "-") == "pytrain-mcp"
        and requirement.marker is not None
        and requirement.marker.evaluate({"extra": "voice"})
        and not requirement.marker.evaluate({"extra": ""})
    ]
    if len(bindings) != 1:
        raise ValueError(
            "GUI voice support must declare one exact pytrain-mcp pin >=0.9.5"
        )
    binding = bindings[0]
    pins = list(binding.specifier)
    if len(pins) != 1 or pins[0].operator != "==" or "*" in pins[0].version:
        raise ValueError(
            "GUI voice support must declare one exact pytrain-mcp pin >=0.9.5"
        )
    sdk = Version(pins[0].version)
    if sdk < Version("0.9.5") or sdk.is_prerelease or sdk.is_devrelease or sdk.local:
        raise ValueError(
            "GUI voice support requires a stable pytrain-mcp release >=0.9.5"
        )
    if not {"openai", "local-voice"} <= binding.extras:
        raise ValueError(
            "GUI voice support must include OpenAI and local-voice dependencies"
        )
    if sdk_version is not None and Version(sdk_version) != sdk:
        raise ValueError(
            "Installed MCP version does not match the GUI's exact voice pin"
        )
    paths = {str(path) for path in distribution.files or []}
    required = {"pytrain_ui/qt/local_voice.py", "pytrain_ui/qt/pycab.py"}
    if not required <= paths:
        raise ValueError("The selected GUI is missing its shared voice controller")
    entry = distribution.locate_file("pytrain_ui/qt/pycab.py").read_text()
    if '"-voice-config"' not in entry:
        raise ValueError("The selected GUI cannot accept a Deck voice configuration")
    return str(sdk) if sdk_version is None else sdk_version


def published_gui_requirement(gui_version):
    """Use the released wheel without waiting for a cached pip index to refresh."""
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?", gui_version):
        raise ValueError("Use a stable numeric GUI version")
    with urllib.request.urlopen(
        f"https://pypi.org/pypi/pycab-qt-nogpio/{gui_version}/json", timeout=30
    ) as response:
        release = json.load(response)
    if release["info"]["version"] != gui_version:
        raise ValueError("Published GUI metadata does not match the requested version")
    filename = f"pycab_qt_nogpio-{gui_version}-py3-none-any.whl"
    wheels = [
        item
        for item in release["urls"]
        if item.get("filename") == filename
        and item.get("packagetype") == "bdist_wheel"
        and not item.get("yanked")
    ]
    if len(wheels) != 1:
        raise ValueError("Expected one usable published universal GUI wheel")
    artifact = wheels[0]
    url = artifact["url"]
    parsed = urlsplit(url)
    digest = artifact.get("digests", {}).get("sha256", "")
    if (
        parsed.scheme != "https"
        or parsed.netloc != "files.pythonhosted.org"
        or not parsed.path.endswith("/" + filename)
        or parsed.query
        or parsed.fragment
        or not re.fullmatch(r"[0-9a-fA-F]{64}", digest)
    ):
        raise ValueError("Invalid published GUI wheel URL or SHA-256")
    return f"pycab-qt-nogpio[voice] @ {url}#sha256={digest}"


def validate_resolved_versions(pins, gui_version, source_versions):
    """Reject a different resolved GUI or core before writing either lock file."""
    if pins.get("pycab-qt-nogpio") != gui_version:
        raise ValueError("The resolved GUI does not match the requested version")
    for name, version in source_versions.items():
        if pins.get(name) != version:
            raise ValueError(f"The resolved {name} does not match its source wheel")
    if "pytrain-ogr-nogpio" not in pins:
        raise ValueError("The resolved payload is missing pytrain-ogr-nogpio")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("gui_version")
    parser.add_argument("flatpak_tag")
    parser.add_argument("--wheels", type=Path)
    args = parser.parse_args()
    try:
        requirements, source_versions = requested_requirements(
            args.gui_version, args.flatpak_tag, args.wheels
        )
    except ValueError as error:
        parser.error(str(error))
    if (
        platform.system() != "Linux"
        or platform.machine() != "x86_64"
        or sys.version_info[:2] != (3, 14)
    ):
        parser.error("Resolve this lock on Linux x86_64 using Python 3.14")
    if args.wheels is None:
        requirements = [published_gui_requirement(args.gui_version)]
    # The GUI's voice extra supplies its exact shared SDK version on the target.
    with tempfile.TemporaryDirectory(prefix="pycab-lock-") as temporary:
        env = Path(temporary)
        subprocess.run([sys.executable, "-m", "venv", str(env)], check=True)
        python = str(env / "bin/python")
        report = env / "report.json"
        subprocess.run(
            [python, "-m", "pip", "install", "--report", str(report), *requirements],
            check=True,
        )
        subprocess.run([python, "-m", "pip", "check"], check=True)
        expected_sdk = subprocess.check_output(
            [
                python,
                "-c",
                (
                    "import importlib.util, importlib.metadata as m, sys; "
                    "s=importlib.util.spec_from_file_location('resolver',sys.argv[1]); "
                    "module=importlib.util.module_from_spec(s); s.loader.exec_module(module); "
                    "print(module.validate_gui_voice(m.distribution('pycab-qt-nogpio'), "
                    "m.version('pytrain-mcp')))"
                ),
                str(Path(__file__).resolve()),
            ],
            text=True,
        ).strip()
        code = "import importlib.metadata as m, json; print(json.dumps({d.metadata['Name'].lower().replace('_','-'): d.version for d in m.distributions() if d.metadata['Name'].lower() != 'pip'}))"
        pins = json.loads(subprocess.check_output([python, "-c", code], text=True))
        validate_resolved_versions(pins, args.gui_version, source_versions)
        if pins.get("pytrain-mcp") != expected_sdk:
            raise ValueError("The Deck SDK must match the GUI's exact voice dependency")
        if any(
            name in pins
            for name in (
                "pytrain-ogr",
                "pytrain-ogr-deck",
                "pycab-qt",
                "gpiozero",
                "guizero",
            )
        ):
            raise SystemExit(
                "The resolved Qt payload contains overlapping or hardware packages"
            )
        artifacts = json.loads(report.read_text())["install"]
        provenance = [
            {
                "name": item["metadata"]["name"],
                "version": item["metadata"]["version"],
                "artifact": item["download_info"],
            }
            for item in artifacts
        ]
        inputs = {
            "gui_version": pins["pycab-qt-nogpio"],
            "core_version": pins["pytrain-ogr-nogpio"],
            "flatpak_tag": args.flatpak_tag,
            "python": platform.python_version(),
            "architecture": platform.machine(),
            "artifacts": provenance,
        }
        Path("requirements-lock.txt").write_text(
            "# PyCab-Qt exact Linux x86_64 dependency lock\n"
            + "".join(f"{name}=={version}\n" for name, version in sorted(pins.items()))
        )
        Path("release-inputs.json").write_text(json.dumps(inputs, indent=2) + "\n")


if __name__ == "__main__":
    main()
