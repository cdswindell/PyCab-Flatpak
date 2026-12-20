"""Identify the pinned sandbox-built server without shipping model weights."""

import hashlib
import json
import platform
import sys
from pathlib import Path

REVISION = "96ec4d9823e9d0211944172da35f9f29134af990"


def main():
    if sys.argv[1] == "--patch":
        path = Path(sys.argv[2])
        source = path.read_text()
        needle = "    ggml_backend_t result = ggml_backend_dev_init(dev, nullptr);"
        if source.count(needle) != 1:
            raise ValueError("Pinned GPU logging location changed")
        path.write_text(
            source.replace(
                needle,
                '    WHISPER_LOG_INFO("benchmark GPU: %s\\n", ggml_backend_dev_description(dev));\n'
                + needle,
            )
        )
        return
    root = Path(sys.argv[1])
    binary = root / "bin/whisper-server"
    (root / "build-info.json").write_text(
        json.dumps(
            {
                "project": "ggml-org/whisper.cpp",
                "revision": REVISION,
                "gpu_backend": "Vulkan",
                "architecture": platform.machine(),
                "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
