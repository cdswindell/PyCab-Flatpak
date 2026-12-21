#
#  PyCab-Flatpak: Steam Deck packaging for PyCab-Qt.
#
#  Copyright (c) 2024-2026 Dave Swindell <pytraininfo.gmail.com>
#
#  SPDX-FileCopyrightText: 2024-2026 Dave Swindell <pytraininfo.gmail.com>
#  SPDX-License-Identifier: LGPL-3.0-only
#
"""Four-part releases retain ordering, pinned artifacts, and installer safeguards."""

import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load_script(filename):
    spec = importlib.util.spec_from_file_location(
        filename.replace("-", "_"), ROOT / "scripts" / filename
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


NEXT = load_script("next-qt-release.py")
RESOLVER = load_script("resolve-qt-lock.py")
VALIDATOR = load_script("validate-qt-lock.py")


class MaintenanceReleaseTests(unittest.TestCase):
    def select(self, version, previous, tags, releases=None):
        requests = []

        def response(url, **_kwargs):
            requests.append(url)
            data = (
                {"releases": releases}
                if url.endswith("nogpio/json")
                else {"urls": [{"yanked": False}]}
            )
            return io.BytesIO(json.dumps(data).encode())

        output = io.StringIO()
        with (
            patch.object(NEXT.sys, "argv", ["next-qt-release.py", version]),
            patch.object(
                NEXT.Path,
                "read_text",
                return_value=json.dumps({"gui_version": previous}),
            ),
            patch.object(NEXT.subprocess, "check_output", return_value=tags),
            patch.object(NEXT.urllib.request, "urlopen", side_effect=response),
            patch("sys.stdout", output),
        ):
            NEXT.main()
        self.assertTrue(any("/pycab-qt/" in url for url in requests))
        self.assertTrue(any("/pycab-qt-nogpio/" in url for url in requests))
        return output.getvalue().strip()

    def test_selection_preserves_four_part_versions_and_never_reuses_a_bundle(self):
        for version, previous, tags, expected in (
            ("2.17.15.1", "2.17.15", "v2.17.15\n", "2.17.15.1 v2.17.16"),
            ("2.17.15.1", "2.17.10", "v2.17.10\n", "2.17.15.1 v2.17.15"),
            ("2.17.16", "2.17.15.1", "v2.17.15.1\n", "2.17.16 v2.17.16.0"),
            ("2.17.15.2", "2.17.15.1", "v2.17.15.1-99\n", "2.17.15.2 v2.17.15.2"),
            ("2.17.15.1", "2.17.15", "v2.17.15.1\n", "2.17.15.1 v2.17.15.2"),
            ("2.17.15.1", "2.17.15", "v2.17.16\n", "2.17.15.1 v2.17.17"),
            ("2.17.15.0", "2.17.15", "v2.17.15\n", "already-built"),
        ):
            with self.subTest(version=version, tags=tags):
                self.assertEqual(self.select(version, previous, tags), expected)
        with self.assertRaisesRegex(SystemExit, "out-of-order"):
            self.select("2.17.15", "2.17.15.1", "v2.17.15.1\n")

    def test_latest_publication_includes_maintenance_releases_and_excludes_yanked_or_alpha_versions(
        self,
    ):
        releases = {
            "2.17.15": [{}],
            "2.17.15.2": [{}],
            "2.17.15.10": [{}],
            "2.17.15.11": [{"yanked": True}],
            "2.17.16a1": [{}],
            "2.17.16.1.1": [{}],
        }
        self.assertEqual(
            self.select("", "2.17.15", "v2.17.15\n", releases), "2.17.15.10 v2.17.16"
        )

    def test_four_part_lock_and_source_wheel_identities_remain_validated(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "requirements-lock.txt").write_text(
                "pycab-qt-nogpio==2.17.15.1\npytrain-ogr-nogpio==2.17.15\n"
            )
            for tag in ("v2.17.15.1", "v2.17.15.1-2", "v2.17.15.1-2-dev.3"):
                inputs = {
                    "gui_version": "2.17.15.1",
                    "core_version": "2.17.15",
                    "flatpak_tag": tag,
                }
                (root / "release-inputs.json").write_text(json.dumps(inputs))
                self.assertEqual(VALIDATOR.validate(root), inputs)
            inputs["flatpak_tag"] = "v2.17.15.1.2"
            (root / "release-inputs.json").write_text(json.dumps(inputs))
            with self.assertRaisesRegex(ValueError, "newer than"):
                VALIDATOR.validate(root)
            self.assertEqual(
                RESOLVER.requested_requirements("2.17.15.1", "v2.17.15.1"),
                (["pycab-qt-nogpio[voice]==2.17.15.1"], {}),
            )
            for filename in (
                "pycab_qt_nogpio-2.17.15.1+g123-py3-none-any.whl",
                "pytrain_ogr_nogpio-2.17.15-py3-none-any.whl",
            ):
                (root / filename).touch()
            requirements, versions = RESOLVER.requested_requirements(
                "2.17.15.1+g123", "v2.17.15.2-dev.1", root
            )
            self.assertEqual(len(requirements), 2)
            self.assertEqual(versions["pycab-qt-nogpio"], "2.17.15.1+g123")

    def test_four_part_published_wheel_is_bound_to_its_exact_filename_and_hash(self):
        filename = "pycab_qt_nogpio-2.17.15.1-py3-none-any.whl"
        url = "https://files.pythonhosted.org/packages/fixture/" + filename
        # PyPI artifact fields retain their exact API spelling.
        # noinspection SpellCheckingInspection
        release = {
            "info": {"version": "2.17.15.1"},
            "urls": [
                {
                    "filename": filename,
                    "packagetype": "bdist_wheel",
                    "url": url,
                    "digests": {"sha256": "ab" * 32},
                }
            ],
        }
        with patch.object(
            RESOLVER.urllib.request,
            "urlopen",
            return_value=io.BytesIO(json.dumps(release).encode()),
        ) as request:
            self.assertEqual(
                RESOLVER.published_gui_requirement("2.17.15.1"),
                "pycab-qt-nogpio[voice] @ " + url + "#sha256=" + "ab" * 32,
            )
        request.assert_called_once_with(
            "https://pypi.org/pypi/pycab-qt-nogpio/2.17.15.1/json", timeout=30
        )


class VersionGateTests(unittest.TestCase):
    @staticmethod
    def run_shell(source, *, arguments=(), **environment):
        return subprocess.run(
            ["bash", "-c", source, "version-check", *arguments],
            env=dict(os.environ, **environment),
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )

    def test_build_and_rollback_guards_accept_four_parts_and_preserve_prerelease_rules(
        self,
    ):
        build = (
            (ROOT / "build-release.sh")
            .read_text()
            .split('if [[ ! "$RELEASE_TAG"', 1)[1]
            .split("\nfi", 1)[0]
        )
        build = 'if [[ ! "$RELEASE_TAG"' + build + "\nfi\n"
        install = (
            (ROOT / "install-release.sh")
            .read_text()
            .split('VERSION=""', 1)[1]
            .split("\nTMP=", 1)[0]
        )
        install = 'VERSION=""' + install + "\n"
        for tag, stable, development in (
            ("v2.17.15", True, True),
            ("v2.17.15.1", True, True),
            ("v2.17.15.1-2", True, True),
            ("v2.17.15.1-dev.2", False, True),
            ("v2.17.15.1.2", False, False),
            ("v2.17.15.1rc1", False, False),
        ):
            with self.subTest(tag=tag):
                self.assertEqual(
                    self.run_shell(build, RELEASE_TAG=tag).returncode == 0, development
                )
                self.assertEqual(
                    self.run_shell(install, arguments=("--version", tag)).returncode
                    == 0,
                    stable,
                )

    @staticmethod
    def metadata(filename, available, installed=None):
        source = (
            (ROOT / filename).read_text().split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            metadata, urls = root / "release.json", root / "urls"
            release = {
                "tag_name": available,
                "assets": [
                    {
                        "name": name,
                        "browser_download_url": f"https://github.com/cdswindell/PyCab-Flatpak/releases/download/{available}/{name}",
                    }
                    for name in ("PyCab.flatpak", "PyCab.flatpak.sha256")
                ],
            }
            metadata.write_text(json.dumps(release))
            arguments = [sys.executable, "-c", source, str(metadata), str(urls)]
            if installed is not None:
                arguments.append(installed)
            result = subprocess.run(
                arguments, capture_output=True, text=True, check=False, timeout=10
            )
            content = urls.read_text() if urls.exists() else ""
        return result, content

    # The host launcher filename is a public command name.
    # noinspection SpellCheckingInspection
    def test_host_updater_orders_four_parts_before_packaging_suffixes_and_blocks_downgrades(
        self,
    ):
        for installed, available, skipped in (
            ("v2.17.15-99", "v2.17.15.1", False),
            ("v2.17.15.1", "v2.17.15.1", True),
            ("v2.17.15.2", "v2.17.15.1", True),
            ("v2.17.15.1-2", "v2.17.15.1-3", False),
            ("v2.17.15.1", "v2.17.16", False),
        ):
            with self.subTest(installed=installed, available=available):
                result, urls = self.metadata("pycab-steam", available, installed)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(urls == "SKIP\n", skipped)
                if not skipped:
                    self.assertIn(f"/download/{available}/PyCab.flatpak\n", urls)
        result, _ = self.metadata("pycab-steam", "v2.17.15.1a1", "v2.17.15")
        self.assertNotEqual(result.returncode, 0)

    def test_installer_accepts_four_part_metadata_and_rejects_nonstable_tags(self):
        result, urls = self.metadata("install-release.sh", "v2.17.15.1-2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("/v2.17.15.1-2/PyCab.flatpak\n", urls)
        for tag in ("v2.17.15a", "v2.17.15.1-dev.1", "v2.17.15.1.2"):
            with self.subTest(tag=tag):
                result, _ = self.metadata("install-release.sh", tag)
                self.assertNotEqual(result.returncode, 0)

    def test_development_workflow_advances_the_last_component_of_the_production_bundle(
        self,
    ):
        source = (ROOT / ".github/workflows/build-development.yml").read_text()
        source = (
            "          match = re.fullmatch"
            + source.split("          match = re.fullmatch", 1)[1].split(
                "          # Only completed", 1
            )[0]
        )
        source = textwrap.dedent(source)
        for tag, expected in (("v2.17.15", "v2.17.16"), ("v2.17.15.1-2", "v2.17.15.2")):
            with self.subTest(tag=tag):
                program = (
                    "import re\nrelease = "
                    + repr({"tag_name": tag})
                    + "\n"
                    + source
                    + "\nprint(base)\n"
                )
                result = subprocess.run(
                    [sys.executable, "-c", program],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), expected)
