"""Exercise release lock rejection and argument forwarding without Flatpak."""

import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "validate_qt_lock", ROOT / "scripts/validate-qt-lock.py"
)
assert SPEC is not None
assert SPEC.loader is not None
VALIDATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATOR)


class QtCutoverTests(unittest.TestCase):
    def test_legacy_lock_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "requirements-lock.txt").write_text("pytrain-ogr-deck==2.16.7\n")
            with self.assertRaisesRegex(ValueError, "Missing pycab-qt-nogpio"):
                VALIDATOR.validate(root)

    def test_independent_versions_are_validated(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "requirements-lock.txt").write_text(
                "pycab-qt-nogpio==0.1.0\npytrain-ogr-nogpio==2.17.2\n"
            )
            inputs = {
                "gui_version": "0.1.0",
                "core_version": "2.17.2",
                "flatpak_tag": "v2.16.8",
            }
            (root / "release-inputs.json").write_text(json.dumps(inputs))
            self.assertEqual(VALIDATOR.validate(root), inputs)
            inputs["flatpak_tag"] = "v0.1.0"
            (root / "release-inputs.json").write_text(json.dumps(inputs))
            with self.assertRaisesRegex(ValueError, "newer than"):
                VALIDATOR.validate(root)

    def test_placeholder_release_metadata_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "requirements-lock.txt").write_text(
                "pycab-qt-nogpio==0.1.0\npytrain-ogr-nogpio==2.17.2\n"
            )
            inputs = {
                "gui_version": None,
                "core_version": None,
                "flatpak_tag": "v2.16.8",
            }
            (root / "release-inputs.json").write_text(json.dumps(inputs))
            with self.assertRaisesRegex(ValueError, "metadata and lock disagree"):
                VALIDATOR.validate(root)

    def test_wrapper_forwards_arguments_in_any_position(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            capture = root / "capture"
            executable = root / "pycab-qt"
            executable.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$CAPTURE"\n')
            executable.chmod(0o755)
            wrapper = root / "wrapper"
            wrapper.write_text(
                (ROOT / "pycab-flatpak")
                .read_text()
                .replace("/app/bin/pycab-qt", str(executable))
            )
            arguments = [
                "--width",
                "1440",
                "-base",
                "192.0.2.1",
                "--controller-profile",
                "/profiles/My Deck.json",
            ]
            environment = dict(
                os.environ,
                HOME=str(root),
                XDG_DATA_HOME=str(root / "data"),
                CAPTURE=str(capture),
            )
            result = subprocess.run(
                ["/bin/sh", str(wrapper), *arguments],
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(capture.read_text().splitlines(), ["-deck", *arguments])


if __name__ == "__main__":
    unittest.main()
