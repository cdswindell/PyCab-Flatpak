# Qt Flatpak cutover

Historical cutover notes follow. As of December 12, 2026, both 2.17.7 GUI
packages passed release verification and were published, and the installed Qt
bundle passed initial Steam Deck launch, Quit, local Restart, and remote Restart
checks. Automatic publication is enabled; the full 2.17.7 publication chain passed. The temporary
ENABLE_QT_RELEASES variable has been removed; use GitHub Actions to disable the
automatic-release workflow when publication needs to be paused. See
[RELEASE_AUTOMATION.md](RELEASE_AUTOMATION.md) for current operation. The stable
Qt release is [v2.17.7](https://github.com/cdswindell/PyCab-Flatpak/releases/tag/v2.17.7).

This draft changes the payload to `pycab-qt-nogpio` with its sole core dependency
`pytrain-ogr-nogpio`. The identity remains io.github.cdswindell.PyCab. The host
pycab-steam updater, exit 42, marker, checksum assets, and persistent paths remain
unchanged. The sandbox invokes pycab-qt -deck and forwards all command arguments.
No in-sandbox pip update is added.

The existing lock is retained as historical reference and is deliberately rejected
by validate-qt-lock.py. The first cutover targets PyCab-Qt 2.17.6 with PyTrain 2.17.6. Once both GUI packages
are published, resolve a new Linux x86_64 Python 3.14.8 lock. It records independent
core, GUI, and increasing Flatpak versions plus downloaded artifact hashes. Bundle
versions start above v2.16.7; the first stable GUI version remains a release decision.

Merge the release gate before the first stable GUI publication: the old
PyLegacy polling/dispatch path is removed. ENABLE_QT_RELEASES defaults to disabled.
Enable it only after a development bundle passes installed Steam Deck acceptance:
client and Base3-server modes, command arguments, fonts/QML/plugins/controllers,
Quit, Restart, Update, checksum rejection, and failed-update recovery. Native
headless tests cannot establish those physical sandbox outcomes.

Development builds accept independent PyCab-Flatpak, PyCab-Qt and PyLegacy refs.
They build both source wheels using their actual Git-derived versions, resolve
target dependencies, and include both source SHAs. Default source refs are the
2.17.6 release tags. Production builds install the published GUI distribution.

The Linux Flatpak build and physical acceptance cannot run on the development Mac.
No tag, PyPI upload, or Flatpak publication is performed by preparing this branch.

## Current cutover verification

The source-backed 2.17.6 candidate passed the Linux build, offscreen QML smoke,
X11 platform-plugin dependency check, font checks, and exported bundle checksum:
https://github.com/cdswindell/PyCab-Flatpak/actions/runs/48899172168

Its development bundle identity is v2.16.8-dev.4; both packaged application
versions are 2.17.6. The proposed stable bundle identity is v2.17.6. Steam Deck
hardware acceptance remains pending.

PyCab-Qt release verification passed all 1,955 unit tests on Python 3.11–3.14,
195 native functional scenarios, and latency verification. Both distribution
variants built, but PyPI rejected the publishing exchange as invalid-publisher:
https://github.com/cdswindell/PyCab-Qt/actions/runs/48899317720

Configure or correct the PyPI trusted publisher for each of pycab-qt and
pycab-qt-nogpio: owner cdswindell, repository PyCab-Qt, workflow release.yml,
environment pypi. Then rerun only the failed publication jobs. Once the packages
are published, resolve the production lock for GUI 2.17.6 and bundle v2.17.6;
the source-backed development artifact is not a published-package lock.
