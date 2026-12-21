"""Validate source-wheel identities and verified development artifact downloads."""

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "resolve_qt_lock", ROOT / "scripts/resolve-qt-lock.py"
)
assert SPEC is not None
assert SPEC.loader is not None
RESOLVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RESOLVER)


class SourceWheelTests(unittest.TestCase):
    @staticmethod
    def requirements(gui, tag, names):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in names:
                (root / f"{name}-py3-none-any.whl").touch()
            result = RESOLVER.requested_requirements(gui, tag, root)
        return result

    def test_both_source_wheels_allow_scm_versions(self):
        version = "2.17.6+g123abc.d20261212"
        requirements, versions = self.requirements(
            version,
            "v2.17.7-dev.1",
            [f"pycab_qt_nogpio-{version}", "pytrain_ogr_nogpio-2.17.7.dev2+g456def"],
        )
        self.assertEqual(len(requirements), 2)
        self.assertEqual(versions["pycab-qt-nogpio"], version)
        self.assertEqual(versions["pytrain-ogr-nogpio"], "2.17.7.dev2+g456def")

    def test_published_package_resolution_remains_stable_only(self):
        self.assertEqual(
            RESOLVER.requested_requirements("2.17.6", "v2.17.6"),
            (["pycab-qt-nogpio[voice]==2.17.6"], {}),
        )
        for version in ("2.17.6+g123abc", "2.17.7.dev1", "2.18.0rc1"):
            with (
                self.subTest(version=version),
                self.assertRaisesRegex(ValueError, "stable numeric"),
            ):
                RESOLVER.requested_requirements(version, "v2.17.7")
        with self.assertRaisesRegex(ValueError, "require both source wheels"):
            RESOLVER.requested_requirements("2.17.6", "v2.17.7-dev.1")

    def test_source_wheels_require_a_development_bundle_identity(self):
        for tag in ("v2.17.6", "v2.17.6-1", "v2.17.7-dev.0"):
            with (
                self.subTest(tag=tag),
                self.assertRaisesRegex(ValueError, "distinct development"),
            ):
                self.requirements("2.17.6", tag, [])

    def test_only_one_gui_and_one_core_nogpio_wheel_are_accepted(self):
        for names in (
            [],
            ["pycab_qt_nogpio-2.17.6"],
            ["pycab_qt_nogpio-2.17.6", "unrelated-1.0.0"],
            ["pycab_qt-2.17.6", "pytrain_ogr_nogpio-2.17.6"],
            ["pycab_qt_nogpio-2.17.6", "pytrain_ogr-2.17.6"],
            ["pycab_qt_nogpio-2.17.6", "pycab_qt_nogpio-2.17.7"],
            [
                "pycab_qt_nogpio-2.17.6",
                "pytrain_ogr_nogpio-2.17.6",
                "extra-1.0.0",
            ],
        ):
            with (
                self.subTest(names=names),
                self.assertRaisesRegex(ValueError, "exactly one GUI and one core"),
            ):
                self.requirements("2.17.6", "v2.17.7-dev.1", names)

    def test_requested_gui_must_match_the_source_wheel(self):
        with self.assertRaisesRegex(ValueError, "GUI source wheel does not match"):
            self.requirements(
                "2.17.7+g123abc",
                "v2.17.7-dev.1",
                ["pycab_qt_nogpio-2.17.6", "pytrain_ogr_nogpio-2.17.6"],
            )

    def test_resolved_gui_and_core_must_match_requested_sources(self):
        versions = {
            "pycab-qt-nogpio": "2.17.6+g123abc",
            "pytrain-ogr-nogpio": "2.17.7.dev1+g456def",
        }
        RESOLVER.validate_resolved_versions(
            versions, versions["pycab-qt-nogpio"], versions
        )
        for package in versions:
            with (
                self.subTest(package=package),
                self.assertRaisesRegex(ValueError, "does not match"),
            ):
                wrong = dict(versions, **{package: "2.17.6"})
                RESOLVER.validate_resolved_versions(
                    wrong, versions["pycab-qt-nogpio"], versions
                )


FAKE_GH = r"""#!/usr/bin/env python3
import json
import os
import shutil
import sys
from pathlib import Path

args = sys.argv[1:]
root = Path(os.environ["FIXTURE_ROOT"])
with (root / "calls").open("a") as output:
    output.write(json.dumps(args) + "\n")
if args[:2] == ["auth", "status"]:
    pass
elif args[:2] == ["workflow", "run"]:
    request = next(arg.split("=", 1)[1] for arg in args if arg.startswith("request_id="))
    (root / "request").write_text(request)
    if os.environ["RETURN_RUN_URL"] == "yes":
        print("https://github.com/cdswindell/PyCab-Flatpak/actions/runs/103")
elif args[:2] == ["run", "list"]:
    query = args[args.index("--jq") + 1]
    request = (root / "request").read_text()
    print("103" if f"Development Flatpak {request}" in query else "999")
elif args[:2] == ["run", "watch"]:
    assert args[2] == "103", args
elif args[0] == "api":
    assert "/runs/103/" in args[1], args
    print("PyCab-development-v2.17.7-dev.1")
elif args[:2] == ["run", "download"]:
    assert args[2] == "103", args
    destination = Path(args[args.index("--dir") + 1])
    shutil.copytree(root / "artifact", destination)
    if os.environ["FAIL_DOWNLOAD"] == "yes":
        raise SystemExit(4)
else:
    raise SystemExit(f"Unexpected gh invocation: {args}")
"""


class DevelopmentDownloadTests(unittest.TestCase):
    def run_download(
        self,
        *,
        return_url=True,
        checksum=True,
        fail_download=False,
        fail_install=False,
        previous_metadata=True,
    ):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        shutil.copy2(ROOT / "build-dev.sh", root / "build-dev.sh")
        tools = root / "bin"
        tools.mkdir()
        gh = tools / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        if fail_install:
            mover = tools / "mv"
            mover.write_text(r"""#!/usr/bin/env python3
import os
import sys
from pathlib import Path

marker = Path(os.environ["FIXTURE_ROOT"]) / "install-failed-once"
if sys.argv[1].endswith("/ready/release-inputs.json") and not marker.exists():
    marker.touch()
    raise SystemExit(6)
os.execv("/bin/mv", ["mv", *sys.argv[1:]])
""")
            mover.chmod(0o755)
        artifact = root / "artifact"
        (artifact / "dist").mkdir(parents=True)
        payload = b"both development source wheels"
        (artifact / "dist/PyCab.flatpak").write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest() if checksum else "0" * 64
        (artifact / "dist/PyCab.flatpak.sha256").write_text(
            digest + "  PyCab.flatpak\n"
        )
        (artifact / "requirements-lock.txt").write_text("development lock\n")
        (artifact / "release-inputs.json").write_text('{"development": true}\n')
        (root / "dist").mkdir()
        (root / "dist/PyCab.flatpak").write_bytes(b"previous bundle")
        (root / "dist/PyCab.flatpak.sha256").write_text("previous checksum")
        (root / "dist/keep").write_text("previous extra file")
        if previous_metadata:
            (root / "dist/requirements-lock.txt").write_text("previous lock")
            (root / "dist/release-inputs.json").write_text("previous inputs")
        production = root / "dist/published-2.17.6"
        production.mkdir()
        (production / "PyCab.flatpak").write_bytes(b"production installer")
        environment = dict(
            os.environ,
            FIXTURE_ROOT=str(root),
            RETURN_RUN_URL="yes" if return_url else "no",
            FAIL_DOWNLOAD="yes" if fail_download else "no",
            PATH=str(tools) + os.pathsep + os.environ["PATH"],
        )
        # These environment names are the launcher's public source-ref overrides.
        # noinspection SpellCheckingInspection
        for name in ("PYCAB_REF", "GUI_REF", "PYLEGACY_REF"):
            environment.pop(name, None)
        result = subprocess.run(
            ["bash", str(root / "build-dev.sh")],
            env=environment,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        calls = [json.loads(line) for line in (root / "calls").read_text().splitlines()]
        return root, result, calls

    def test_nested_artifact_is_verified_and_exact_returned_run_is_used(self):
        root, result, calls = self.run_download()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            (root / "dist/PyCab.flatpak").read_bytes(),
            b"both development source wheels",
        )
        self.assertTrue((root / "dist/requirements-lock.txt").is_file())
        self.assertTrue((root / "dist/release-inputs.json").is_file())
        self.assertEqual((root / "dist/keep").read_text(), "previous extra file")
        self.assertEqual(
            (root / "dist/published-2.17.6/PyCab.flatpak").read_bytes(),
            b"production installer",
        )
        self.assertFalse(any(call[:2] == ["run", "list"] for call in calls))
        dispatch = next(call for call in calls if call[:2] == ["workflow", "run"])
        for name in ("pycab_ref", "gui_ref", "pylegacy_ref"):
            self.assertIn(f"{name}=master", dispatch)

    def test_older_gh_uses_the_unique_dispatch_identifier(self):
        _, result, calls = self.run_download(return_url=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(any(call[:2] == ["run", "list"] for call in calls))

    def test_checksum_failure_preserves_previous_download(self):
        root, result, _ = self.run_download(checksum=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("checksum verification failed", result.stderr)
        self.assertEqual((root / "dist/PyCab.flatpak").read_bytes(), b"previous bundle")
        self.assertEqual(
            (root / "dist/PyCab.flatpak.sha256").read_text(), "previous checksum"
        )
        self.assertTrue((root / "dist/keep").is_file())
        self.assertFalse(list(root.glob(".pycab-development.*")))

    def test_partial_install_failure_rolls_back_only_owned_outputs(self):
        for previous_metadata in (True, False):
            with self.subTest(previous_metadata=previous_metadata):
                root, result, _ = self.run_download(
                    fail_install=True, previous_metadata=previous_metadata
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue((root / "install-failed-once").is_file())
                self.assertEqual(
                    (root / "dist/PyCab.flatpak").read_bytes(), b"previous bundle"
                )
                self.assertEqual(
                    (root / "dist/PyCab.flatpak.sha256").read_text(),
                    "previous checksum",
                )
                if previous_metadata:
                    self.assertEqual(
                        (root / "dist/requirements-lock.txt").read_text(),
                        "previous lock",
                    )
                    self.assertEqual(
                        (root / "dist/release-inputs.json").read_text(),
                        "previous inputs",
                    )
                else:
                    self.assertFalse((root / "dist/requirements-lock.txt").exists())
                    self.assertFalse((root / "dist/release-inputs.json").exists())
                self.assertEqual(
                    (root / "dist/keep").read_text(), "previous extra file"
                )
                self.assertEqual(
                    (root / "dist/published-2.17.6/PyCab.flatpak").read_bytes(),
                    b"production installer",
                )
                self.assertFalse(list(root.glob(".pycab-development.*")))

    def test_partial_download_failure_preserves_previous_download(self):
        root, result, _ = self.run_download(fail_download=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((root / "dist/PyCab.flatpak").read_bytes(), b"previous bundle")
        self.assertEqual(
            (root / "dist/PyCab.flatpak.sha256").read_text(), "previous checksum"
        )
        self.assertTrue((root / "dist/keep").is_file())
        self.assertFalse(list(root.glob(".pycab-development.*")))


if __name__ == "__main__":
    unittest.main()
