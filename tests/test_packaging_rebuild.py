"""Packaging-only repairs retain every pinned artifact and dependency version."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "revise_bundle",
    Path(__file__).resolve().parents[1] / "scripts/revise-bundle-tag.py",
)
REVISION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REVISION)


class PackagingRebuildTests(unittest.TestCase):
    def test_revision_changes_only_the_bundle_tag(self):
        original = {
            "gui_version": "2.20.1",
            "core_version": "2.20.1",
            "flatpak_tag": "v2.20.1",
            "artifacts": [
                {"name": "pytrain-mcp", "version": "0.9.5", "artifact": "same"}
            ],
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "release-inputs.json"
            path.write_text(json.dumps(original))
            REVISION.revise("2.20.1", "v2.20.1-1", path)
            actual = json.loads(path.read_text())
            self.assertEqual(actual.pop("flatpak_tag"), "v2.20.1-1")
            self.assertEqual(
                actual,
                {key: value for key, value in original.items() if key != "flatpak_tag"},
            )

    def test_invalid_revision_or_gui_changes_leave_metadata_untouched(self):
        for gui, tag in [
            ("2.20.2", "v2.20.1-2"),
            ("2.20.1", "v2.20.1-1"),
            ("2.20.1", "v2.20.1"),
            ("2.20.1", "v2.20.2-1"),
            ("2.20.1", "development"),
        ]:
            with (
                self.subTest(gui=gui, tag=tag),
                tempfile.TemporaryDirectory() as folder,
            ):
                path = Path(folder) / "release-inputs.json"
                original = '{"gui_version":"2.20.1","flatpak_tag":"v2.20.1-1"}'
                path.write_text(original)
                with self.assertRaises(ValueError):
                    REVISION.revise(gui, tag, path)
                self.assertEqual(path.read_text(), original)
