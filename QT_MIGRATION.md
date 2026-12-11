# Qt Flatpak cutover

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
