# PyCab-Qt Flatpak release automation

A PyCab-Qt release owns the rebuild trigger. PyLegacy tags no longer trigger a
Flatpak release. The two GUI variants are built from one tag; Flatpak installs
pycab-qt-nogpio with pytrain-ogr-nogpio.

Core, GUI, and bundle versions are independent. Select the first stable GUI
version separately; resolve a compatible core package (currently at least 2.17.2).
The bundle version must always increase.
requirements-lock.txt pins exact target-platform dependencies, and release-inputs.json
records core/GUI/bundle identities and downloaded artifact hashes.

## First cutover

1. Merge the automatic-release gate before the first stable GUI publication.
2. Use the already released PyTrain 2.17.2 or a newer compatible core package,
   and configure PyPI trusted publishers for both GUI names.
3. Publish the validated GUI tag. Its protected publication workflow builds both variants.
4. Generate the target lock using ./update-lock.sh GUI_VERSION FLATPAK_TAG, or use
   source-backed build-development.yml for pre-publication acceptance.
5. Test the development bundle on Steam Deck: client/server modes, arguments,
   controller input, fonts, Quit, Restart, Update and failed-update recovery.
6. After acceptance, enable repository variable ENABLE_QT_RELEASES=true and configure
   the flatpak-production environment. The GUI repository needs PYCAB_DISPATCH_TOKEN
   with permission to dispatch this repository. No token is stored in source.

Automatic releases listen for pycab-qt-release events, with scheduled polling as
recovery. They verify both published GUI variants, resolve a fresh Linux x86_64
Python 3.14.8 lock, commit its exact inputs, select a newer bundle tag, and dispatch
release.yml. The old legacy lock is intentionally refused until regenerated.

## Development

Set PYCAB_REF to the packaging branch, PYLEGACY_REF to the core branch, and GUI_REF
to the PyCab-Qt branch before running ./build-dev.sh. Source builds use prospective
versions only inside the development artifact and record both source commits.
They do not publish packages or releases.

The application ID and pycab-steam host updater are unchanged. The host continues
to handle exit 42, update markers, bundle/checksum verification, and recovery.
The sandbox never runs pip to update itself. Existing config and custom engine
images remain in persistent cache storage.

For a failed production build, rerun release.yml against the existing bundle tag;
creating another GUI release is unnecessary. New packaging changes require a newer
bundle revision. See QT_MIGRATION.md for acceptance gates and current limitations.
