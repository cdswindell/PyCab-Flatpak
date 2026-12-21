"""Deck voice is opt-in; credentials independently enable cloud interpretation."""

import importlib.util
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "deck_voice", ROOT / "scripts/prepare-deck-voice.py"
)
VOICE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VOICE)


class VoicePackagingTests(unittest.TestCase):
    def test_explicit_voice_without_credentials_prepares_local_only_config(self):
        for contents in (None, "LAYOUT_NAME=test\n", "OPENAI_API_KEY=\n"):
            with (
                self.subTest(contents=contents),
                tempfile.TemporaryDirectory() as temporary,
            ):
                root = Path(temporary)
                if contents is not None:
                    (root / ".env").write_text(contents)
                ensure = Mock()
                feature = SimpleNamespace(
                    read_voice_feature_config=lambda _: SimpleNamespace(
                        configured=False
                    )
                )
                with patch.dict(
                    sys.modules,
                    {
                        "pytrain_mcp.feature_config": feature
                        if contents is not None
                        else None,
                        "pytrain_mcp.speech_models": SimpleNamespace(
                            GGML_SMALL_EN="pinned", ensure_model=ensure
                        ),
                        "pytrain_mcp.whisper_local": SimpleNamespace(
                            check_binary=Mock()
                        ),
                        "openai": None,
                    },
                ):
                    config = VOICE.prepare(root, root / "config", root / "cache")
                values = json.loads(config.read_text())
                self.assertTrue(values["enabled"])
                self.assertEqual(values["backend"], "vulkan")
                self.assertNotIn("cloud_env_file", values)
                ensure.assert_called_once_with("pinned", root / "cache/ggml-small.en")

    def test_explicit_opt_in_uses_persistent_cache_and_references_credentials(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ".env").write_text("OPENAI_API_KEY=test-placeholder\n")
            ensure = Mock()
            feature = SimpleNamespace(
                read_voice_feature_config=lambda _: SimpleNamespace(configured=True)
            )
            with patch.dict(
                sys.modules,
                {
                    "pytrain_mcp.feature_config": feature,
                    "pytrain_mcp.speech_models": SimpleNamespace(
                        GGML_SMALL_EN="pinned", ensure_model=ensure
                    ),
                    "pytrain_mcp.whisper_local": SimpleNamespace(check_binary=Mock()),
                },
            ):
                config = VOICE.prepare(root, root / "config", root / "persistent-cache")
            ensure.assert_called_once_with(
                "pinned", root / "persistent-cache/ggml-small.en"
            )
            values = json.loads(config.read_text())
            self.assertEqual(values["cloud_env_file"], str((root / ".env").resolve()))
            self.assertNotIn("test-placeholder", config.read_text())
            self.assertEqual(values["backend"], "vulkan")

    def test_vocabulary_updates_the_old_default_and_preserves_custom_hints(self):
        for previous, expected in (
            (None, VOICE.DEFAULT_VOCABULARY),
            (
                VOICE.DEFAULT_VOCABULARY.rstrip() + " Main line or siding.\n",
                VOICE.DEFAULT_VOCABULARY,
            ),
            ("Custom railway words.\n", "Custom railway words.\n"),
        ):
            with (
                self.subTest(previous=previous),
                tempfile.TemporaryDirectory() as temporary,
            ):
                root = Path(temporary)
                (root / ".env").write_text("OPENAI_API_KEY=test-placeholder\n")
                config_root = root / "config"
                config_root.mkdir()
                vocabulary = config_root / "railway-vocabulary.txt"
                if previous is not None:
                    vocabulary.write_text(previous)
                feature = SimpleNamespace(
                    read_voice_feature_config=lambda _: SimpleNamespace(configured=True)
                )
                with patch.dict(
                    sys.modules,
                    {
                        "pytrain_mcp.feature_config": feature,
                        "pytrain_mcp.speech_models": SimpleNamespace(
                            GGML_SMALL_EN="pinned", ensure_model=Mock()
                        ),
                        "pytrain_mcp.whisper_local": SimpleNamespace(
                            check_binary=Mock()
                        ),
                    },
                ):
                    VOICE.prepare(root, config_root, root / "cache")
                self.assertEqual(vocabulary.read_text(), expected)
                self.assertNotIn("Main line or siding.", vocabulary.read_text())

    def test_launcher_uses_voice_switch_and_preserves_other_arguments(self):
        for arguments, prepared, forwarded in [
            ([], False, []),
            (["-client"], False, ["-client"]),
            (["-voice"], True, []),
            (["--voice", "-client"], True, ["-client"]),
            (
                ["-client", "-voice", "-server", "layout host:5110"],
                True,
                ["-client", "-server", "layout host:5110"],
            ),
            (["-voice", "--voice"], True, []),
            (["-h"], False, ["-h"]),
            (["-voice", "--help"], False, ["--help"]),
            (["-voice", "-help"], False, ["-help"]),
            (["-voice", "-v"], False, ["-v"]),
            (["-voice", "-version"], False, ["-version"]),
            (["-voice", "--version"], False, ["--version"]),
            (["-voice-config=/custom.json"], False, ["-voice-config=/custom.json"]),
            (
                ["-voice", "--voice-config=/custom.json"],
                False,
                ["--voice-config=/custom.json"],
            ),
            (
                ["-voice", "-voice-config", "/custom path.json"],
                False,
                ["-voice-config", "/custom path.json"],
            ),
        ]:
            with (
                self.subTest(arguments=arguments),
                tempfile.TemporaryDirectory() as temporary,
            ):
                root = Path(temporary)
                runtime = root / "runtime"
                runtime.mkdir()
                (runtime / ".env").write_text("OPENAI_API_KEY=test-placeholder\n")
                marker = root / "prepared"
                helper = root / "helper.py"
                helper.write_text(
                    f"from pathlib import Path; Path({str(marker)!r}).touch(); print('/voice.json')"
                )
                executable = root / "cab"
                executable.write_text('#!/bin/sh\nprintf "%s\n" "$@"\n')
                executable.chmod(0o700)
                launcher = root / "launcher"
                source = (ROOT / "pycab-flatpak").read_text()
                source = source.replace("/app/bin/python3", shlex.quote(sys.executable))
                source = source.replace("/app/bin/prepare-deck-voice", str(helper))
                source = source.replace("/app/bin/pycab-qt", str(executable))
                launcher.write_text(source)
                result = subprocess.run(
                    ["sh", str(launcher), *arguments],
                    env={
                        "PATH": "/usr/bin:/bin",
                        "HOME": str(root),
                        "XDG_DATA_HOME": str(root),
                    },
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.assertEqual(marker.exists(), prepared)
                expected = ["-deck", *forwarded]
                if prepared:
                    expected += ["-voice-config", "/voice.json"]
                self.assertEqual(result.stdout.splitlines(), expected)

    def test_release_gate_rejects_old_gui_and_accepts_voice_capable_wheel(self):
        spec = importlib.util.spec_from_file_location(
            "voice_resolver", ROOT / "scripts/resolve-qt-lock.py"
        )
        resolver = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(resolver)
        with tempfile.TemporaryDirectory() as temporary:
            entry = Path(temporary) / "pycab.py"
            entry.write_text('parser.add_argument("-voice-config")')
            distribution = SimpleNamespace(
                metadata=SimpleNamespace(get_all=lambda _: ["voice"]),
                requires=['pytrain-mcp[openai,local-voice]==0.9.5; extra == "voice"'],
                files=["pytrain_ui/qt/pycab.py", "pytrain_ui/qt/local_voice.py"],
                locate_file=lambda _: entry,
            )
            for version in ("0.9.5", "0.9.7"):
                distribution.requires = [
                    f'pytrain-mcp[openai,local-voice]=={version}; extra == "voice"'
                ]
                self.assertEqual(
                    resolver.validate_gui_voice(distribution, version), version
                )
            with self.assertRaisesRegex(ValueError, "does not match"):
                resolver.validate_gui_voice(distribution, "0.9.5")
            for spec in (">=0.9.5", "==0.9.*", "==0.9.8rc1"):
                distribution.requires = [
                    f'pytrain-mcp[openai,local-voice]{spec}; extra == "voice"'
                ]
                with self.assertRaises(ValueError):
                    resolver.validate_gui_voice(distribution)
            distribution.requires = [
                'pytrain-mcp[openai,local-voice]==0.9.3; extra == "voice"'
            ]
            with self.assertRaisesRegex(ValueError, "0.9.5"):
                resolver.validate_gui_voice(distribution)
            distribution.metadata = SimpleNamespace(get_all=lambda _: [])
            with self.assertRaisesRegex(ValueError, "voice extra"):
                resolver.validate_gui_voice(distribution)

    def test_manifest_builds_pinned_runtime_not_model(self):
        text = (ROOT / "io.github.cdswindell.PyCab.yml").read_text()
        self.assertIn("--socket=pulseaudio", text)
        self.assertIn("96ec4d9823e9d0211944172da35f9f29134af990", text)
        self.assertIn("-DGGML_VULKAN=ON", text)
        self.assertNotIn("ggml-small.en.bin", text)

    def test_native_sealing_is_final_and_installed_bundle_checks_precede_upload(self):
        manifest = (ROOT / "io.github.cdswindell.PyCab.yml").read_text()
        cleanup, modules = manifest.split("\nmodules:", 1)
        self.assertIn("cleanup-commands:", cleanup)
        self.assertIn("seal-vulkan-build.py /app/lib/pycab-voice", cleanup)
        self.assertIn("check_binary(Path('/app/lib/pycab-voice'))", cleanup)
        self.assertNotIn(
            "python3 scripts/seal-vulkan-build.py /app/lib/pycab-voice", modules
        )
        for name, upload in (
            ("release.yml", "Package Steam Deck installer"),
            ("build-development.yml", "Upload development bundle"),
        ):
            workflow = (ROOT / ".github/workflows" / name).read_text()
            self.assertLess(
                workflow.index("Validate the installed voice bundle"),
                workflow.index(upload),
            )

    def test_final_native_metadata_matches_postprocessed_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            binary = root / "bin/whisper-server"
            binary.parent.mkdir()
            binary.write_bytes(b"unstripped executable with debug information")
            binary.write_bytes(b"final stripped executable")
            subprocess.run(
                [sys.executable, str(ROOT / "scripts/seal-vulkan-build.py"), str(root)],
                check=True,
            )
            import hashlib

            metadata = json.loads((root / "build-info.json").read_text())
            self.assertEqual(
                metadata["binary_sha256"],
                hashlib.sha256(binary.read_bytes()).hexdigest(),
            )
            self.assertEqual(metadata["gpu_backend"], "Vulkan")

    def test_bundle_validation_propagates_native_startup_failures(self):
        for code in (0, 7):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                bundle = root / "PyCab.flatpak"
                bundle.write_bytes(b"test bundle")
                calls = root / "calls"
                flatpak = root / "flatpak"
                flatpak.write_text(
                    '#!/bin/sh\nprintf "%s\\n" "$1" >> "$CALLS"\n'
                    'if test "$1" = run; then exit "$CHECK_EXIT"; fi\n'
                )
                flatpak.chmod(0o700)
                result = subprocess.run(
                    [
                        "bash",
                        str(ROOT / "scripts/validate-voice-bundle.sh"),
                        str(bundle),
                    ],
                    env={
                        "PATH": str(root) + ":/usr/bin:/bin",
                        "CALLS": str(calls),
                        "CHECK_EXIT": str(code),
                    },
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, code)
                self.assertEqual(calls.read_text().splitlines(), ["install", "run"])

    def test_normal_release_resolves_voice_in_target_lock(self):
        spec = importlib.util.spec_from_file_location(
            "voice_requirement_resolver", ROOT / "scripts/resolve-qt-lock.py"
        )
        resolver = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(resolver)
        requirements, _ = resolver.requested_requirements("2.20.1", "v2.20.1")
        self.assertEqual(requirements, ["pycab-qt-nogpio[voice]==2.20.1"])


if __name__ == "__main__":
    unittest.main()
