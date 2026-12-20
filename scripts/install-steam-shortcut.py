#!/usr/bin/env python3
"""Safely add PyCab to Steam's non-Steam library (Steam must be exited)."""

import argparse
import os
import shutil
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

APP = "PyCab"
COLLISION_NAME = "PyCab (Flatpak)"
APP_ID = "io.github.cdswindell.PyCab"
HOME = Path.home()
LAUNCHER = HOME / ".local/bin/pycab-steam"
ICON = (
    HOME / f".local/share/flatpak/exports/share/icons/hicolor/512x512/apps/{APP_ID}.png"
)
ART = Path(__file__).resolve().parent.parent / "artwork"


def read_cstr(raw, offset):
    end = raw.find(b"\0", offset)
    if end < 0:
        raise ValueError("Unterminated VDF string")
    return raw[offset:end].decode("utf-8", "surrogateescape"), end + 1


def parse(raw, offset=0):
    fields = []
    while offset < len(raw):
        kind = raw[offset]
        offset += 1
        if kind == 8:
            return fields, offset
        key, offset = read_cstr(raw, offset)
        if kind == 0:
            value, offset = parse(raw, offset)
        elif kind == 1:
            value, offset = read_cstr(raw, offset)
        elif kind == 2:
            if offset + 4 > len(raw):
                raise ValueError("Truncated VDF integer")
            value = raw[offset : offset + 4]
            offset += 4
        elif kind == 7:
            if offset + 8 > len(raw):
                raise ValueError("Truncated VDF uint64")
            value = raw[offset : offset + 8]
            offset += 8
        else:
            raise ValueError(f"Unsupported VDF type {kind}; no changes made")
        fields.append((kind, key, value))
    raise ValueError("Unterminated VDF object")


def encode(fields):
    result = bytearray()
    for kind, key, value in fields:
        result.append(kind)
        result += key.encode("utf-8", "surrogateescape") + b"\0"
        if kind == 0:
            result += encode(value)
        elif kind == 1:
            result += value.encode("utf-8", "surrogateescape") + b"\0"
        else:
            result += value
    return bytes(result) + b"\x08"


def string(fields, name):
    return next(
        (
            value
            for kind, key, value in fields
            if kind == 1 and key.lower() == name.lower()
        ),
        None,
    )


def shortcut_id(exe, name):
    return (zlib.crc32((exe + name).encode("utf-8")) | 0x80000000) & 0xFFFFFFFF


def is_flatpak_shortcut(fields):
    """Match the Flatpak launcher rather than an unrelated shortcut's name."""
    exe = (string(fields, "exe") or "").strip().strip('"')
    options = string(fields, "LaunchOptions") or ""
    return exe == str(LAUNCHER) or (
        "flatpak" in exe.lower() and APP_ID in (exe + " " + options)
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if (
        subprocess.run(
            ["pgrep", "-x", "steam"], capture_output=True, check=False
        ).returncode
        == 0
    ):
        sys.exit("Steam is running. Choose Steam > Exit, then rerun.")
    if not LAUNCHER.is_file() or not ICON.is_file():
        sys.exit(f"Missing launcher or Flatpak icon: {LAUNCHER}, {ICON}")

    configs = sorted(
        p
        for p in (HOME / ".local/share/Steam/userdata").glob("*/config")
        if p.parent.name.isdigit()
    )
    if len(configs) != 1:
        sys.exit(
            f"Expected one Steam user configuration; found {len(configs)}. No changes made."
        )
    config = configs[0]
    path = config / "shortcuts.vdf"
    raw = path.read_bytes() if path.exists() else b"\x00shortcuts\x00\x08"
    header = b"\x00shortcuts\x00"
    if not raw.startswith(header):
        sys.exit("Unknown Steam shortcuts format; no changes made.")
    try:
        entries, end = parse(raw, len(header))
        if raw[end:] not in (b"", bytes([8])) or any(
            kind != 0 for kind, _, _ in entries
        ):
            raise ValueError("Unexpected shortcut structure")
        matches = [
            (key, fields) for _, key, fields in entries if is_flatpak_shortcut(fields)
        ]
        if len(matches) > 1:
            raise ValueError("Multiple Flatpak PyCab shortcuts found; no changes made")
        existing_names = {string(fields, "appname") for _, _, fields in entries}
    except ValueError as exc:
        sys.exit(f"Cannot safely edit Steam shortcuts: {exc}")

    if matches:
        fields = matches[0][1]
        appid_field = next(
            (
                value
                for kind, key, value in fields
                if kind == 2 and key.lower() == "appid"
            ),
            None,
        )
        if appid_field is None:
            sys.exit("Existing Flatpak PyCab shortcut has no appid; no changes made.")
        appid = struct.unpack("<I", appid_field)[0]
        print(
            "Existing Flatpak PyCab shortcut found; preserving shortcut and controller settings."
        )
    else:
        name = APP if APP not in existing_names else COLLISION_NAME
        if name in existing_names:
            sys.exit(f"Shortcut name {name!r} is already taken; no changes made.")
        exe = f'"{LAUNCHER}"'
        appid = shortcut_id(exe, name)
        index = str(max((int(key) for _, key, _ in entries), default=-1) + 1)

        def s(key, value):
            return (1, key, value)

        def n(key, value):
            return (2, key, struct.pack("<I", value))

        fields = [
            n("appid", appid),
            s("appname", name),
            s("exe", exe),
            s("StartDir", f'"{HOME}"'),
            s("icon", str(ICON)),
            s("ShortcutPath", ""),
            s("LaunchOptions", ""),
            n("IsHidden", 0),
            n("AllowDesktopConfig", 1),
            n("AllowOverlay", 1),
            n("OpenVR", 0),
            n("Devkit", 0),
            s("DevkitGameID", ""),
            n("DevkitOverrideAppID", 0),
            n("LastPlayTime", 0),
            (0, "tags", []),
        ]
        entries.append((0, index, fields))
        print(f"Adding {name} as a non-Steam game.")

    sidebar_source = ART / "sidebar.png"
    sidebar_icon = HOME / ".local/share/icons/pycab-steam.png"
    update_sidebar = sidebar_source.is_file()
    if update_sidebar:
        icon_field = (1, "icon", str(sidebar_icon))
        positions = [i for i, (_, key, _) in enumerate(fields) if key.lower() == "icon"]
        if len(positions) != 1 or fields[positions[0]][0] != 1:
            sys.exit("PyCab shortcut icon field is ambiguous; no changes made.")
        fields[positions[0]] = icon_field
    artwork = config / "grid" / f"{appid}.png"
    if args.dry_run:
        print(
            f"DRY RUN: shortcut file {path}; artwork {artwork}; assets available: {ART.is_dir()}"
        )
        return
    if not matches or update_sidebar:
        if path.exists():
            backup = path.with_name(f"shortcuts.vdf.backup-{int(time.time())}")
            shutil.copy2(path, backup)
            print(f"Backup: {backup}")
        # Validate serialization before modifying Steam's shortcut file.
        serialized = header + encode(entries) + raw[end:]
        checked, checked_end = parse(serialized, len(header))
        if checked != entries or serialized[checked_end:] != raw[end:]:
            sys.exit("Shortcut serialization round-trip failed; no changes made.")
        temp = path.with_name("shortcuts.vdf.pycab-tmp")
        try:
            temp.write_bytes(serialized)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    if update_sidebar:
        sidebar_icon.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sidebar_source, sidebar_icon)
    artwork.parent.mkdir(parents=True, exist_ok=True)
    assets = {
        f"{appid}.png": "landscape.png",
        f"{appid}p.png": "portrait.png",
        f"{appid}_hero.png": "hero.png",
        f"{appid}_logo.png": "square.png",
    }
    if ART.is_dir() and all((ART / name).is_file() for name in assets.values()):
        for filename, asset in assets.items():
            shutil.copyfile(ART / asset, artwork.parent / filename)
        print("Installed landscape, portrait, hero, and logo artwork.")
    else:
        shutil.copyfile(ICON, artwork)
        print("Artwork package not found; installed fallback icon.")
    print("Steam shortcut and grid artwork ready. Restart Steam.")
    print("In Steam: PyCab > Properties > Controller > Disable Steam Input.")


if __name__ == "__main__":
    main()
