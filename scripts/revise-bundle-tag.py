"""Create a packaging-only revision without changing the resolved dependency payload."""

import argparse
import json
import re
from pathlib import Path


def revise(gui_version, tag, path=Path("release-inputs.json")):
    inputs = json.loads(path.read_text())
    if inputs.get("gui_version") != gui_version:
        raise ValueError("A packaging rebuild must retain the current GUI version")
    pattern = r"(v[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?)(?:-([1-9][0-9]*))?"
    old, new = (
        re.fullmatch(pattern, inputs.get("flatpak_tag", "")),
        re.fullmatch(pattern, tag),
    )
    if (
        old is None
        or new is None
        or old.group(1) != new.group(1)
        or int(new.group(2) or 0) <= int(old.group(2) or 0)
    ):
        raise ValueError("Use a strictly increasing revision of the current bundle tag")
    inputs["flatpak_tag"] = tag
    path.write_text(json.dumps(inputs, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("gui_version")
    parser.add_argument("flatpak_tag")
    args = parser.parse_args()
    revise(args.gui_version, args.flatpak_tag)
