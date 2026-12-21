#!/usr/bin/env bash
# CI runners only: install the finished bundle and validate inside its Platform runtime.
# No microphone, model download, credentials, or layout connection is used.
set -euo pipefail
bundle="${1:?Usage: validate-voice-bundle.sh PATH_TO_BUNDLE}"
[[ -f "$bundle" ]] || { echo "Missing Flatpak bundle: $bundle" >&2; exit 1; }
flatpak install --user --noninteractive --assumeyes --reinstall --bundle "$bundle"
flatpak run --user --command=/app/bin/python3 io.github.cdswindell.PyCab -c '
from pathlib import Path
from pytrain_mcp.whisper_local import check_binary
binary, build = check_binary(Path("/app/lib/pycab-voice"))
assert build["revision"] == "96ec4d9823e9d0211944172da35f9f29134af990"
assert build["gpu_backend"] == "Vulkan"
print("Installed Flatpak speech runtime verified:", binary)
'
