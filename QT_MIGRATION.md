# Qt Flatpak cutover

This draft changes the payload to `pycab-qt-nogpio` with its sole core dependency
`pytrain-ogr-nogpio`. The identity remains io.github.cdswindell.PyCab. The host
pycab-steam updater, exit 42, marker, checksum assets, and persistent paths remain
unchanged. The sandbox invokes pycab-qt -deck and forwards all command arguments.
No in-sandbox pip update is added.

The existing lock is retained as historical reference and is deliberately rejected
by validate-qt-lock.py. PyTrain 2.17.2 already supplies the required core package. Once both GUI packages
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
They build both source wheels, resolve their target dependencies, and include both
source SHAs. SETUPTOOLS_SCM_PRETEND_VERSION is used only for prospective development
artifacts; production uses actual published versions. The development-only
GUI version 0.1.0 is not a choice of the first stable GUI release. The prospective
core version must satisfy the selected GUI requirement (currently at least 2.17.2).

The Linux Flatpak build and physical acceptance cannot run on the development Mac.
No tag, PyPI upload, or Flatpak publication is performed by preparing this branch.
