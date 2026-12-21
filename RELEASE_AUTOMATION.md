# PyCab-Qt Flatpak release automation

A PyCab-Qt release owns the rebuild trigger. PyLegacy tags no longer trigger a
Flatpak release. The two GUI variants are built from one tag; Flatpak installs
pycab-qt-nogpio with pytrain-ogr-nogpio.

Core, GUI, and bundle versions are independent. Select the first stable GUI
version separately; resolve a compatible core package (currently at least 2.17.2).
The bundle version must always increase.
requirements-lock.txt pins exact target-platform dependencies, and release-inputs.json
records core/GUI/bundle identities and downloaded artifact hashes.

## Maintenance versions

Stable GUI packages and Flatpak tags accept three or four numeric components,
including `2.17.15.1` and `v2.17.15.1`. Missing fourth components compare as zero.
A fourth component sorts before the existing `-N` bundle packaging suffix:
`v2.17.15-99 < v2.17.15.1 < v2.17.15.1-1 < v2.17.15.2`.
The existing `-dev.N` convention remains available for development builds.

Automatic releases preserve the latest bundle stream’s number of components.
A four-part GUI release therefore stays in a three-part bundle stream until a
four-part bundle tag is deliberately introduced. For example, GUI `2.17.15.1`
uses bundle `v2.17.15` after `v2.17.10`, or `v2.17.16` after `v2.17.15`.
If the candidate bundle identity does not advance the stream, increment its last
numeric component instead of reusing a tag. The full GUI version remains pinned
independently in the lock.

Older installed update checkers and host launchers reject four-part bundle tags.
Ship a three-part bridge bundle containing the updated PyTrain checker and host
launcher before switching an existing installation to four-part bundle tags, or
update its installer/host launcher manually. Changing repository scripts alone
does not update already installed launchers.

## First cutover

1. Merge the automatic-release gate before the first stable GUI publication.
2. Use the already released PyTrain 2.17.2 or a newer compatible core package,
   and configure PyPI trusted publishers for both GUI names.
3. Publish the validated GUI tag. Its protected publication workflow builds both variants.
4. Generate the target lock using ./update-lock.sh GUI_VERSION FLATPAK_TAG, or use
   source-backed build-development.yml for pre-publication acceptance.
5. Test the development bundle on Steam Deck: client/server modes, arguments,
   controller input, fonts, Quit, Restart, Update and failed-update recovery.
6. After acceptance, enable the automatic-release workflow in GitHub Actions.
   The GUI repository needs PYCAB_DISPATCH_TOKEN with permission to dispatch this
   repository. No token is stored in source. The job uses the flatpak-production
   environment. Disable the workflow in Actions to pause automatic publication;
   the temporary ENABLE_QT_RELEASES cutover variable is no longer used.

Automatic releases listen for pycab-qt-release events, with weekly polling on
Sunday at 09:17 UTC as recovery. Release notifications still trigger an immediate
check. They verify both published GUI variants, resolve a fresh Linux x86_64
Python 3.14.8 lock, commit its exact inputs, select a newer bundle tag, and dispatch
release.yml. The old legacy lock is intentionally refused until regenerated.

## Development

Use development builds to test new PyCab-Qt **and** PyTrain code together before
publishing either Python package. The workflow builds a `pycab-qt-nogpio` wheel
from PyCab-Qt and a `pytrain-ogr-nogpio` wheel from PyLegacy, then resolves their
compatible third-party dependencies on Linux x86_64. It uses those two local
wheels in the Flatpak; PyPI publication is not a prerequisite for the selected
GUI or core source. Dependency compatibility is still checked.

### Select all three sources

| Helper variable / workflow input | Repository | Selects |
| --- | --- | --- |
| `PYCAB_REF` / `pycab_ref` | `cdswindell/PyCab-Flatpak` | Packaging scripts, manifest, and host launcher |
| `GUI_REF` / `gui_ref` | `cdswindell/PyCab-Qt` | Qt GUI source and resources |
| `PYLEGACY_REF` / `pylegacy_ref` | `cdswindell/PyLegacy` | PyTrain core source |

For a normal development build, select `master` for **all three**. Do not leave
the GUI or core pinned to a release tag when the intent is to test their current
development versions. A branch selects its current commit when the workflow
checks it out. A tag selects a named release or other fixed reference. A full
commit SHA identifies the exact source to repeat later. Record the resolved
commits from the build rather than assuming a branch stayed unchanged.

The helper uses `PYCAB_REF` both to load the workflow and to select packaging
source, so set it to an existing branch or tag containing the workflow. `GUI_REF`
and `PYLEGACY_REF` may also be full commit SHAs. For an exact packaging SHA, use
the direct workflow command below: keep `--ref` as a workflow-containing branch
or tag and pass the SHA as `pycab_ref` separately.

### Build with the helper

On the Mac or another development computer with `gh` authenticated:

```bash
PYCAB_REF=master GUI_REF=master PYLEGACY_REF=master ./build-dev.sh
```

All three helper and workflow input defaults are `master`; spelling them out
makes the intended source selection clear. To test feature branches, replace each
ref with the branch under test. The helper watches its dispatched GitHub run to
completion, downloads the artifact, verifies the bundle checksum, and normalizes
its nested layout into these local files:

- `dist/PyCab.flatpak`
- `dist/PyCab.flatpak.sha256`
- `dist/requirements-lock.txt`
- `dist/release-inputs.json`

The helper updates these four output files only after the new download and
checksum verification succeed, preserving other files already in `dist/`. Copy
this four-file set elsewhere if you want to keep several downloaded versions.
A direct GitHub artifact download retains the nested layout described below
instead of these normalized helper paths.

### Dispatch the workflow directly

The equivalent explicit source selection is:

```bash
gh workflow run build-development.yml \
  --repo cdswindell/PyCab-Flatpak \
  --ref master \
  -f pycab_ref=master \
  -f gui_ref=master \
  -f pylegacy_ref=master
```

Replace the three input values independently with branches, tags, or full commit
SHAs as needed. `--ref master` chooses the version of the workflow definition;
`pycab_ref` chooses the packaging checkout used inside that workflow. For
repeatable source testing, use the three commit SHAs recorded by a prior build.

Open the run URL from `gh workflow run` to watch the build and download its
artifact, or list the recent runs:

```bash
gh run list --repo cdswindell/PyCab-Flatpak --workflow build-development.yml
```

To download a selected artifact, set `RUN_ID` to that run's ID and `ARTIFACT`
to its displayed artifact name, then run:

```bash
gh run download "$RUN_ID" --repo cdswindell/PyCab-Flatpak \
  --name "$ARTIFACT" --dir "dist/development-$RUN_ID"
```

For that command, the bundle and checksum are
`dist/development-$RUN_ID/dist/PyCab.flatpak` and
`dist/development-$RUN_ID/dist/PyCab.flatpak.sha256`. The downloaded artifact root
also contains `requirements-lock.txt` and `release-inputs.json`. GitHub retains
these development artifacts for seven days; keep a local copy of candidates you
need longer.

### Versions and provenance

The development artifact is named `PyCab-development-vX.Y.Z-dev.N`. The workflow
assigns its bundle label independently of the Python package versions; this label
is not a newly published Git tag or release. Each source wheel retains the version
derived from its Git checkout, including development/local metadata where present.
A tagged checkout may therefore report a release version while a later source
commit reports additional development metadata. GUI and core versions need not
have the same suffix or version number.

`requirements-lock.txt` records the exact package versions. `release-inputs.json`
records the GUI/core versions, bundle label, dependency artifacts, and hashes.
The installed bundle's `/app/share/pycab/build-info` also records the resolved
PyCab-Flatpak, PyCab-Qt, and PyLegacy commit SHAs. On a Deck with the candidate
installed, inspect it without starting the GUI:

```bash
flatpak run --command=cat io.github.cdswindell.PyCab /app/share/pycab/build-info
```

Use these identities to confirm **both** intended development packages reached
the bundle. No prospective release number is substituted merely to make a
source build look like a published package.

### Development artifacts versus stable releases

A successful development run creates an installable Flatpak, its SHA-256 checksum,
and provenance files in **Actions artifacts**. It does not upload either Python
package to PyPI, create a stable Flatpak release, or enable automatic publication.
Stable builds use the exact published packages and validated production lock.
`install-release.sh` downloads the latest **stable release**; it does not select
an Actions development artifact.

Copy the candidate bundle and its matching checksum to the Deck together. In
the directory containing both files, verify before installing:

```bash
sha256sum -c PyCab.flatpak.sha256
flatpak install --user --reinstall -y PyCab.flatpak
```

The development build uses the same application ID as the stable build, so this
replaces the installed PyCab application rather than creating another copy.
Persistent application data is retained. Test client/server connection, launch
arguments, physical controls, fonts, Quit, Restart, and Update through the host
launcher as applicable; automated build checks do not establish physical-device
acceptance. Keep the candidate's metadata and test results together. A passing
source build does not publish or approve a stable release.

The application ID and pycab-steam host updater are unchanged. The host continues
to handle exit 42, update markers, bundle/checksum verification, and recovery.
The sandbox never runs pip to update itself. Existing config and custom engine
images remain in persistent cache storage.

For a failed production build, rerun release.yml against the existing bundle tag;
creating another GUI release is unnecessary. New packaging changes require a newer
bundle revision. See QT_MIGRATION.md for acceptance gates and current limitations.


For a packaging-only correction to the currently published GUI, manually run
`auto-release.yml` with that `gui_version` and `rebuild=true`. This preserves the
GUI/core versions and creates a new immutable packaging revision such as
`v2.20.1-1`. Normal scheduled and GUI-publication runs still skip an already-built
GUI. The same lock, build, installed-bundle validation and publication gates apply.
