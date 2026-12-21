"""Opt-in Deck voice preparation before Qt starts; never opens a microphone."""

import contextlib
import json
import os
import sys
from pathlib import Path

DEFAULT_VOCABULARY = (
    "Railway vocabulary: engine, train, diesel, switcher, horn, whistle, bell, "
    "train brake, coupler, headlight, throttle, momentum. "
    "Smoke is on, off, low, medium, high. Throw switch through or out.\n"
)


def prepare(runtime, config_root, cache_root):
    env = Path(runtime) / ".env"
    # The launcher calls this only for -voice. Credentials enable cloud text
    # interpretation; their absence never disables local voice recognition.
    cloud_enabled = False
    if env.is_file():
        from pytrain_mcp.feature_config import read_voice_feature_config

        cloud_enabled = read_voice_feature_config(env).configured
    from pytrain_mcp.speech_models import GGML_SMALL_EN, ensure_model
    from pytrain_mcp.whisper_local import check_binary

    native = Path("/app/lib/pycab-voice")
    check_binary(native)
    model = Path(cache_root) / "ggml-small.en"
    with contextlib.redirect_stdout(sys.stderr):
        ensure_model(GGML_SMALL_EN, model)
    root = Path(config_root)
    root.mkdir(parents=True, exist_ok=True)
    vocabulary = root / "railway-vocabulary.txt"
    # Upgrade the previous shipped default while preserving user-written hints.
    if not vocabulary.exists() or vocabulary.read_text().strip() == (
        DEFAULT_VOCABULARY.strip() + " Main line or siding."
    ):
        vocabulary.write_text(DEFAULT_VOCABULARY)
    config = root / "voice.json"
    temporary = root / "voice.json.tmp"
    values = {
        "enabled": True,
        "backend": "vulkan",
        "native_dir": str(native),
        "model_dir": str(model),
        "vocabulary_file": str(vocabulary),
        "roster_vocabulary": True,
    }
    if cloud_enabled:
        values["cloud_env_file"] = str(env.resolve())
    temporary.write_text(json.dumps(values, indent=2) + "\n")
    temporary.chmod(0o600)
    temporary.replace(config)
    return config


def main():
    try:
        config = prepare(
            Path.cwd(),
            Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
            / "pycab-qt/voice",
            Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
            / "pytrain-voice",
        )
    except Exception:  # noqa: BLE001 - optional setup must not prevent manual operation.
        # Voice setup must not stop manual cab operation; never print credentials.
        print("Optional voice setup failed; starting the manual cab.", file=sys.stderr)
        return
    if config is not None:
        print(config)


if __name__ == "__main__":
    main()
