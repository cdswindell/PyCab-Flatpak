#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" == --dry-run ]]; then
  echo "Automatic Qt releases require ENABLE_QT_RELEASES=true after platform acceptance."
  echo "Use ./update-lock.sh GUI_VERSION FLATPAK_TAG to prepare and test a lock first."
  exit 0
fi
gh workflow run auto-release.yml --repo cdswindell/PyCab-Flatpak --ref master
echo "Requested the guarded PyCab-Qt release workflow."
