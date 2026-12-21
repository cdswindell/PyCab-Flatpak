# Optional voice in normal Deck updates

Normal release lock resolution installs the GUI's `voice` extra, including the
exact shared MCP release declared by that GUI. New GUI releases can declare newer
MCP versions without another Flatpak SDK pin.
The Flatpak builds pinned whisper.cpp inside its own SDK with Vulkan, rather than
copying the benchmark's host-linked executable. A pinned SPIRV-Headers module
supplies the CMake package missing from the SDK; its build-only files are removed
from the finished bundle. A PulseAudio socket exposes input
through the session's PipeWire/PulseAudio service. These resources add disk usage
to the Deck package, but do not load a recognizer or open a microphone by default.

Add `-voice` to PyCab's **Steam Launch Options** to enable local voice input.
Removing that option starts the manual cab, even when a key is present in `.env`.
For a Desktop Mode terminal launch, use:

```bash
flatpak run io.github.cdswindell.PyCab -voice
```

`--voice` is an equivalent spelling. Without either switch, the normal launcher
does not run voice preparation, initialize MCP, or download/load a speech model.
An advanced explicit `-voice-config PATH` remains an independent opt-in and takes
precedence over automatic preparation. Help/version requests never provision voice.

An OpenAI API key is **optional** for voice. A literal `OPENAI_API_KEY` in the
persistent runtime `.env` enables optional OpenAI text interpretation:

```text
/home/deck/.var/app/io.github.cdswindell.PyCab/data/runtime/.env
```

Without that file or key, `-voice` still enables local transcription and local
commands. An inherited `OPENAI_API_KEY` alone does not enable cloud interpretation.
The key does not enable voice by itself. Voice setup failure starts the manual
cab, and credentials are never printed or copied into the voice configuration.
If PyTrain first synchronizes the file from the server, restart to enable cloud
interpretation; local voice does not depend on that synchronization.

On first enabled launch the verified small.en model is downloaded before Qt starts.
It stays under Flatpak's persistent XDG cache across updates; weights are not in
MCP or in the Flatpak. Allow the initial download to finish in Desktop Mode.
Subsequent starts reuse valid weights. The worker uses Vulkan, beam5 and railway
vocabulary with unique roster words. L4/R4 use the existing push-to-talk mapping;
L5/R5 remain chatter. Text interpretation uses the configured key; audio stays local.

## Validation and release requirement

Regenerate the Linux x86_64/Python3.14 lock through the existing release workflow
for each newly published GUI. Packaging-only revisions preserve the exact existing
lock and artifact provenance. Do not manually add guessed transitive versions. The new GUI must
contain the shared voice controller and accept `-voice-config`.

Mac cannot run the Linux Flatpak SDK. CI must verify Vulkan headers and `glslc`
availability, build/link the native server, resolve the voice lock and run pip
check. Actual Deck testing must verify GPU selection, microphone permission/device,
L4/R4 capture, first-download/cache reuse, target selection and stop behavior.
This change has not been hardware-validated or published. No new release tag is
created by the source changes. Normal PyCab tag dispatch remains the release path.

## Release automation and nonpublishing validation

A normal branch push does not publish a Flatpak. `auto-release.yml` runs weekly,
on manual dispatch, or on the `pycab-qt-release` repository dispatch sent by the
PyCab release workflow. It resolves and validates a fresh target lock **before**
committing release inputs or creating a Flatpak tag. Capability validation rejects
GUI wheels without the voice extra, one exact stable MCP pin at least 0.9.5 with
its OpenAI/local-voice extras, the
shared controller, and the `-voice-config` entry path. Direct bundle builds apply
the same capability check after installation. Both published and development
wheel resolution use this gate.

After publishing a compatible GUI, the existing automatic repository dispatch is
sufficient. A manual lock-only check is:

```bash
gh workflow run update-lock.yml --repo cdswindell/PyCab-Flatpak \
  -f gui_version=YOUR_PUBLISHED_GUI_VERSION -f flatpak_tag=YOUR_NEXT_FLATPAK_TAG
```

Before publishing the GUI, validate the SDK and native Vulkan module using the
existing **nonpublishing** development workflow, pinned to reviewed commits:

```bash
gh workflow run build-development.yml --repo cdswindell/PyCab-Flatpak \
  -f pycab_ref=FLATPAK_COMMIT -f gui_ref=PYCAB_COMMIT -f pylegacy_ref=CORE_COMMIT
```

This workflow resolves source wheels on Linux/Python3.14, builds the bundle, and
uploads a development artifact without creating a production release tag.
Help/version requests and both separated and `=PATH` explicit voice-config flags
skip voice provisioning entirely.


Native executable checksums are sealed in final manifest cleanup, after each
module's ELF stripping/debug extraction. Both development and release workflows
install the exported bundle on their disposable CI runner and run the SDK's
checksum/launch check inside the actual Platform runtime before uploading or
publishing it. This does not open a microphone, download model weights, connect
to a layout, or read credentials. Runtime checksum verification remains enabled.
The validation script reinstalls the app and is intended for disposable CI runners.

The resolved and installed SDK version must match the GUI's exact declared pin.
Ranges, wildcard pins, prereleases, and mismatched installed SDK versions are
rejected before a release lock/tag is written. Source GUI wheels use the same
`voice` extra so development and published resolution follow identical rules.
