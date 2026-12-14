# PyCab Flatpak

[![Latest Release](https://img.shields.io/github/v/release/cdswindell/PyCab-Flatpak?label=Latest%20Release)](https://github.com/cdswindell/PyCab-Flatpak/releases/latest)
[![Release Build](https://github.com/cdswindell/PyCab-Flatpak/actions/workflows/release.yml/badge.svg)](https://github.com/cdswindell/PyCab-Flatpak/actions/workflows/release.yml)
[![PyTrain Version](https://img.shields.io/github/v/tag/cdswindell/PyLegacy?label=PyTrain)](https://github.com/cdswindell/PyLegacy/tags)
[![PyCab-Qt Version](https://img.shields.io/github/v/tag/cdswindell/PyCab-Qt?label=PyCab-Qt)](https://github.com/cdswindell/PyCab-Qt/tags)

**New Steam Deck?** Follow [the complete installation guide](INSTALL_STEAM_DECK.md), including optional SSH setup, Flatpak installation, Steam shortcut configuration, and controller testing.

Steam Deck Flatpak packaging for PyCab, the controller for [PyTrain (PyLegacy)](https://github.com/cdswindell/PyLegacy). The Flatpak launches the Qt interface from `pycab-qt-nogpio`, with `pytrain-ogr-nogpio` providing the PyTrain runtime. Release builds install exact published package versions; source-backed development builds are also available. See the [latest published PyCab release](https://github.com/cdswindell/PyCab-Flatpak/releases/latest) for the current release.

## Requirements

- Steam Deck running SteamOS with internet access and sufficient storage.
- Git, curl, Python 3, Flatpak, and SHA-256 tools (normally available on SteamOS).
- Reachable PyTrain server (client mode) or Lionel Base 3 (server mode).
- Desktop Mode to exit Steam before the installer edits its library.

Installing a published release does **not** require a Python environment or a local build.

## Install on a new Steam Deck (recommended)

1. From **Gaming Mode**, press the physical **STEAM** button on the left side of the Deck.
2. Select **Power**, then **Switch to Desktop**.
   
   <img src="docs/images/switch-to-desktop.jpg" alt="Steam Deck Power menu showing Switch to Desktop" width="360">

3. Wait for the KDE desktop to appear.
4. Open the Steam desktop app's **Steam** menu and select **Exit**; wait until Steam has fully closed.
5. Open the application launcher in the lower-left corner and launch **Konsole**.
6. In Konsole on the Deck (or over SSH), run:

   ```bash
   cd ~
   git clone https://github.com/cdswindell/PyCab-Flatpak.git
   cd PyCab-Flatpak
   ./install-release.sh
   ```
7. When installation finishes, double-click **Return to Gaming Mode** on the desktop. In Gaming Mode, open **STEAM > Library > Non-Steam** and look for the **PyCab** icon.
8. Before launching PyCab, open its **Properties > Controller** settings and select **Disable Steam Input**. PyCab reads the Deck's physical controls directly; Steam Input can interfere with touchscreen button releases and slider dragging.
9. Select **PyCab**, then **Play**.

For more detail, see [the Steam Deck installation guide](INSTALL_STEAM_DECK.md#1-prepare-the-deck).

The script fetches the **latest published GitHub release**, verifies its Flatpak checksum, installs the user Flatpak and host launcher, creates the PyCab non-Steam shortcut, and installs custom Steam artwork. It backs up Steam's shortcuts file and preserves other shortcuts. If Steam is still running, shortcut creation is deferred until you exit Steam and run the command printed by the installer.

Restart Steam or return to Gaming Mode, open **Library > Non-Steam > PyCab**, set **Properties > Controller > Disable Steam Input**, and select **Play**. The Flatpak installer cannot change Steam's per-shortcut controller setting. See [INSTALL_STEAM_DECK.md](INSTALL_STEAM_DECK.md) for complete setup, SSH, and client/server options.

**Do not use `/usr/bin/flatpak` as the Steam shortcut target.** The installer configures `~/.local/bin/pycab-steam` to support in-program updates and relaunches outside the sandbox.

## Client and server modes

**Recommended: client mode with a dedicated PyTrain server.** Leave Steam's **PyCab > Properties > Shortcut > Launch Options** empty (the default). PyCab then connects to a separate PyTrain server. For the most complete Lionel control setup, run that server on a dedicated computer (such as a Raspberry Pi) connected to **both the Lionel Base 3 over Wi-Fi/network and an LCS Ser2 over USB**. This arrangement avoids relying on the Base 3 alone for functions that require the LCS connection and keeps the Steam Deck focused on being a handheld controller.

**Alternative: run PyCab in server mode on the Steam Deck.** In Steam, open **PyCab > Properties > Shortcut** and set **Launch Options** to:

| Launch Options | Mode |
| --- | --- |
| *(empty)* | **Client (recommended):** connect to your separate PyTrain server. |
| `-base` | **Server:** connect to a Base 3 discovered on the network. |
| `-base 192.168.4.100` | **Server:** connect to a Base 3 at that IP address (replace with yours). |

The Deck must be able to reach the Base 3; automatic discovery also requires compatible network settings. A Deck running server mode with only a Base 3 connection may not offer the same coverage as a dedicated server with both Base 3 and LCS Ser2 connections.

For a local graphical Konsole test (not over SSH):

```bash
flatpak run io.github.cdswindell.PyCab              # client mode
flatpak run io.github.cdswindell.PyCab -base        # server; discover Base 3
flatpak run io.github.cdswindell.PyCab -base 192.168.4.100  # server; specific Base 3
```

## Update PyCab when a new release is published

From Desktop Mode, **exit Steam completely** and run on the Deck (or over SSH):

```bash
cd ~/PyCab-Flatpak
git pull --ff-only origin master
./install-release.sh
```

`git pull` updates the installer and artwork; `install-release.sh` downloads and verifies the latest **published** Flatpak, reinstalls it without deleting application data, and refreshes Steam integration. The existing shortcut and controller settings are preserved. You can also use **Update PyCab** in the application to request a verified update through the host launcher. Checks do not install updates automatically.

## Alternative: standalone ZIP (no Git)

If you prefer not to clone the repository, download `PyCab-Installer.zip` from the [latest GitHub release](https://github.com/cdswindell/PyCab-Flatpak/releases/latest), extract it, and run `bash install-bundle.sh` inside the extracted `PyCab-Installer` directory. It also verifies the checksum and installs Steam integration. For future updates, download a new ZIP and rerun its installer.

## Developer installation and removal

`install.sh` is a **developer/checkout-oriented** alternative, not the recommended first-install procedure. By default it downloads the latest Flatpak without the release checksum verification performed by `install-release.sh` or `install-bundle.sh`. With `--build`, it builds locally using Flatpak Builder and the checked-in published-package lock. To test development versions of both PyCab and PyTrain, use the [source-backed development build](#build-development-versions-of-pycab-and-pytrain) instead.

```bash
# On Steam Deck, from a repository checkout:
bash install.sh --build
```

To uninstall, remove the PyCab shortcut from Steam manually, then run `bash uninstall.sh` from a checkout, or `flatpak uninstall --user io.github.cdswindell.PyCab` if you only have the ZIP. Uninstalling the Flatpak does not remove its application data or Steam artwork automatically.

## Building and publishing

The release automation follows published `pycab-qt` and `pycab-qt-nogpio`
versions. It resolves `pytrain-ogr-nogpio` through the GUI package requirement,
then locks every dependency for Linux x86_64 and the bundled Python interpreter.
See [RELEASE_AUTOMATION.md](RELEASE_AUTOMATION.md) for the initial Qt cutover,
release setup, and recovery procedures.

### Build development versions of PyCab and PyTrain

Development builds compile **both** PyCab-Qt and PyTrain from their selected
GitHub sources. From this packaging checkout, use GitHub CLI (`gh`) with access
to the repository's Actions workflows:

```bash
PYCAB_REF=master GUI_REF=master PYLEGACY_REF=master ./build-dev.sh
```

`PYCAB_REF` selects this Flatpak repository, `GUI_REF` selects
[`cdswindell/PyCab-Qt`](https://github.com/cdswindell/PyCab-Qt), and
`PYLEGACY_REF` selects
[`cdswindell/PyLegacy`](https://github.com/cdswindell/PyLegacy). The example tests
current development code from all three repositories; neither Python package
has to be published to PyPI first. Use compatible development refs when testing
changes across the GUI and core together.

The helper starts and watches **Build Development Flatpak**, downloads its
versioned development artifact, and verifies the checksum. It normalizes the
artifact's nested layout into local `dist/PyCab.flatpak` and
`dist/PyCab.flatpak.sha256`, alongside the exact dependency lock and release-input
metadata. A direct download from GitHub keeps the artifact's nested `dist/`
directory. The development workflow does not create a stable GitHub release or
publish Python packages.
See [development build instructions](RELEASE_AUTOMATION.md#development) for direct
workflow commands, branch/tag/commit selection, version checks, and testing limits.

### Build published versions

For a published GUI version, run `./update-lock.sh GUI_VERSION FLATPAK_TAG` to
prepare a release lock. Flatpak tags must advance beyond the installed version;
when possible, the bundle version matches the GUI version. Never move an
existing release tag. Packaging-only releases advance the bundle independently.

A developer can also build locally with `bash build-release.sh` on a Linux host
with Flatpak Builder.

## Packaging and cache notes

`requirements-lock.txt` pins the exact Linux/x86_64 Python environment used
by GitHub Actions (Python 3.14.8). PyCab-Qt and PyLegacy specify the
supported dependency ranges in their package metadata; the Flatpak lock pins the resolved versions.
These are version locks, **not a hash-locked dependency set**.

The Flatpak includes Qt, Python, PyCab, and PyTrain, so installation on the Deck
does not compile them. The launcher uses the Qt UI; the Tk Deck interface is retired. It grants broad device access so pygame/SDL and
Deck-specific controls can access the required devices.

From PyTrain 2.12.4 onward, the launcher sets `PYTRAIN_CACHE_DIR` to
persistent Flatpak application storage. Engine images, product metadata,
and accessory configuration use its `engine_images/`, `engine_info/`,
and `config/` subdirectories. Raspberry Pi installations without that
variable retain their existing relative cache paths.
