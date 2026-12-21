"""Exercise release lock rejection and argument forwarding without Flatpak."""

import hashlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "validate_qt_lock", ROOT / "scripts/validate-qt-lock.py"
)
assert SPEC is not None
assert SPEC.loader is not None
VALIDATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATOR)
NEXT_SPEC = importlib.util.spec_from_file_location(
    "next_qt_release", ROOT / "scripts/next-qt-release.py"
)
assert NEXT_SPEC is not None
assert NEXT_SPEC.loader is not None
NEXT_RELEASE = importlib.util.module_from_spec(NEXT_SPEC)
NEXT_SPEC.loader.exec_module(NEXT_RELEASE)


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
                "-width",
                "1440",
                "-base",
                "192.0.2.1",
                "-controller-profile",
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


class BundleVersionTests(unittest.TestCase):
    def select(self, gui_version, previous_gui, tags, *, rebuild=False, bundle=None):
        metadata = json.dumps(
            {"gui_version": previous_gui, "flatpak_tag": bundle or f"v{previous_gui}"}
        )
        packages = json.dumps({"urls": [{"yanked": False}]}).encode()
        output = io.StringIO()
        with (
            patch.object(
                NEXT_RELEASE.sys,
                "argv",
                ["next-qt-release.py", gui_version]
                + (["--rebuild"] if rebuild else []),
            ),
            patch.object(NEXT_RELEASE.Path, "read_text", return_value=metadata),
            patch.object(NEXT_RELEASE.subprocess, "check_output", return_value=tags),
            patch.object(
                NEXT_RELEASE.urllib.request,
                "urlopen",
                side_effect=lambda *a, **k: io.BytesIO(packages),
            ),
            patch("sys.stdout", output),
        ):
            NEXT_RELEASE.main()
        return output.getvalue().strip()

    def test_cutover_matches_gui_version_above_legacy_bundle(self):
        self.assertEqual(self.select("2.17.6", None, "v2.16.7\n"), "2.17.6 v2.17.6")

    def test_lower_gui_version_still_advances_flatpak_stream(self):
        self.assertEqual(self.select("1.0.0", None, "v2.16.7\n"), "1.0.0 v2.16.8")

    def test_packaging_tag_cannot_be_reused(self):
        self.assertEqual(self.select("2.17.6", "2.17.5", "v2.17.6\n"), "2.17.6 v2.17.7")

    def test_already_locked_gui_is_not_rebuilt(self):
        self.assertEqual(self.select("2.17.6", "2.17.6", "v2.17.6\n"), "already-built")

    def test_explicit_rebuild_keeps_gui_and_creates_a_packaging_revision(self):
        self.assertEqual(
            self.select("2.20.1", "2.20.1", "v2.20.1\n", rebuild=True),
            "2.20.1 v2.20.1-1",
        )

    def test_packaging_rebuild_never_reuses_an_existing_revision(self):
        self.assertEqual(
            self.select(
                "2.20.1",
                "2.20.1",
                "v2.20.1\nv2.20.1-1\nv2.20.1-3\n",
                rebuild=True,
                bundle="v2.20.1-1",
            ),
            "2.20.1 v2.20.1-4",
        )

    def test_rebuild_preserves_independent_bundle_width(self):
        self.assertEqual(
            self.select(
                "2.20.0.1",
                "2.20.0.1",
                "v2.20.1\n",
                rebuild=True,
                bundle="v2.20.1",
            ),
            "2.20.0.1 v2.20.1-1",
        )

    def test_rebuild_rejects_an_unversioned_bundle(self):
        with self.assertRaisesRegex(SystemExit, "stable current Flatpak tag"):
            self.select("2.20.1", "2.20.1", "", rebuild=True, bundle="development")


class HostRestartTests(unittest.TestCase):
    def test_server_mode_is_detected_after_other_arguments(self):
        for arguments in (
            ["-row-height", "small", "-base", "192.0.2.1"],
            ["-debug", "-ser2"],
            ["-server", "192.0.2.1"],
        ):
            with (
                self.subTest(arguments=arguments),
                tempfile.TemporaryDirectory() as temporary,
            ):
                root = Path(temporary)
                state = root / "state"
                capture = root / "sleep-result"
                flatpak = root / "flatpak"
                flatpak.write_text(
                    '#!/bin/sh\nif [ ! -f "$STATE" ]; then touch "$STATE"; exit 42; fi\nexit 0\n'
                )
                flatpak.chmod(0o755)
                sleeper = root / "sleep"
                sleeper.write_text('#!/bin/sh\nprintf "%s\\n" "$1" > "$CAPTURE"\n')
                sleeper.chmod(0o755)
                wrapper = root / "launcher"
                wrapper.write_text(
                    (ROOT / "pycab-steam")
                    .read_text()
                    .replace("/usr/bin/flatpak", str(flatpak))
                )
                env = dict(
                    os.environ,
                    HOME=str(root),
                    STATE=str(state),
                    CAPTURE=str(capture),
                    PATH=str(root) + os.pathsep + os.environ["PATH"],
                )
                result = subprocess.run(
                    ["bash", str(wrapper), *arguments],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                delay = int(capture.read_text())
                if "-base" in arguments or "-ser2" in arguments:
                    self.assertEqual(delay, 1)
                else:
                    self.assertTrue(8 <= delay <= 12, delay)


class HostUpdateTests(unittest.TestCase):
    def test_legacy_bundle_updates_only_after_checksum_verification(self):
        for valid_checksum in (True, False):
            with (
                self.subTest(valid_checksum=valid_checksum),
                tempfile.TemporaryDirectory() as temporary,
            ):
                root = Path(temporary)
                tools = root / "bin"
                tools.mkdir()
                assets = root / "assets"
                assets.mkdir()
                bundle = assets / "PyCab.flatpak"
                bundle.write_bytes(b"Qt bundle fixture")
                digest = (
                    hashlib.sha256(bundle.read_bytes()).hexdigest()
                    if valid_checksum
                    else "0" * 64
                )
                (assets / "PyCab.flatpak.sha256").write_text(
                    digest + "  PyCab.flatpak\n"
                )
                release = {
                    "tag_name": "v2.17.6",
                    "assets": [
                        {
                            "name": name,
                            "browser_download_url": "https://github.com/cdswindell/PyCab-Flatpak/releases/download/v2.17.6/"
                            + name,
                        }
                        for name in ("PyCab.flatpak", "PyCab.flatpak.sha256")
                    ],
                }
                (assets / "latest").write_text(json.dumps(release))
                fake_flatpak = tools / "flatpak"
                fake_flatpak.write_text("""#!/bin/sh
if [ "$1" = install ]; then
  printf '%s\n' "$*" >> "$INSTALLS"
  exit 0
fi
if [ "$2" = --command=cat ]; then
  case "$4" in
    */release-tag) echo v2.16.7 ;;
    */build-info) echo 'PyCab-Qt 2.17.6' ;;
    */pycab-steam) printf '#!/bin/sh\nexit 0\n' ;;
    *) exit 1 ;;
  esac
  exit 0
fi
if [ ! -f "$STATE" ]; then touch "$STATE"; exit 42; fi
exit 0
""")
                (tools / "curl").write_text("""#!/usr/bin/env python3
import os, shutil, sys
from pathlib import Path
args = sys.argv[1:]
destination = args[args.index('-o') + 1]
url = next(a for a in args if a.startswith('https://'))
shutil.copyfile(Path(os.environ['ASSETS']) / url.rsplit('/', 1)[-1], destination)
""")
                (tools / "sha256sum").write_text("""#!/usr/bin/env python3
import hashlib, sys
from pathlib import Path
digest, filename = Path(sys.argv[2]).read_text().split()
sys.exit(0 if hashlib.sha256(Path(filename).read_bytes()).hexdigest() == digest else 1)
""")
                (tools / "sleep").write_text("#!/bin/sh\nexit 0\n")
                (tools / "date").write_text("#!/bin/sh\necho test-time\n")
                for tool in tools.iterdir():
                    tool.chmod(0o755)
                request = (
                    root
                    / ".var/app/io.github.cdswindell.PyCab/data/pycab-update-request"
                )
                request.parent.mkdir(parents=True)
                request.write_text("update\n")
                wrapper = root / "launcher"
                wrapper.write_text(
                    (ROOT / "pycab-steam")
                    .read_text()
                    .replace("/usr/bin/flatpak", str(fake_flatpak))
                )
                installs = root / "installs"
                environment = dict(
                    os.environ,
                    HOME=str(root),
                    ASSETS=str(assets),
                    STATE=str(root / "state"),
                    INSTALLS=str(installs),
                    PATH=str(tools) + os.pathsep + os.environ["PATH"],
                )
                result = subprocess.run(
                    ["bash", str(wrapper), "-server", "192.0.2.1"],
                    env=environment,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(
                    installs.exists(), valid_checksum, result.stdout + result.stderr
                )
                self.assertFalse(request.exists())
                if valid_checksum:
                    self.assertIn("Update succeeded; relaunching.", result.stdout)
                    self.assertTrue((root / ".local/bin/pycab-steam").is_file())
                else:
                    self.assertIn(
                        "PyCab update failed; relaunching the existing installation.",
                        result.stderr,
                    )


if __name__ == "__main__":
    unittest.main()
