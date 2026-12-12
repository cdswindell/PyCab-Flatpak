"""Resolve published Qt dependencies on the Flatpak target interpreter/architecture."""

import argparse
import json
import platform
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("gui_version")
    parser.add_argument("flatpak_tag")
    parser.add_argument("--wheels", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", args.gui_version):
        parser.error("Use a stable numeric GUI version")
    if (
        platform.system() != "Linux"
        or platform.machine() != "x86_64"
        or sys.version_info[:2] != (3, 14)
    ):
        parser.error("Resolve this lock on Linux x86_64 using Python 3.14")
    with tempfile.TemporaryDirectory(prefix="pycab-lock-") as temporary:
        env = Path(temporary)
        subprocess.run([sys.executable, "-m", "venv", str(env)], check=True)
        python = str(env / "bin/python")
        requirements = [f"pycab-qt-nogpio=={args.gui_version}"]
        if args.wheels:
            requirements = [
                str(path.resolve()) for path in sorted(args.wheels.glob("*.whl"))
            ]
            if len(requirements) != 2:
                parser.error(
                    "Development builds require exactly one GUI and one core wheel"
                )
        report = env / "report.json"
        subprocess.run(
            [python, "-m", "pip", "install", "--report", str(report), *requirements],
            check=True,
        )
        subprocess.run([python, "-m", "pip", "check"], check=True)
        code = "import importlib.metadata as m, json; print(json.dumps({d.metadata['Name'].lower().replace('_','-'): d.version for d in m.distributions() if d.metadata['Name'].lower() != 'pip'}))"
        pins = json.loads(subprocess.check_output([python, "-c", code], text=True))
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
