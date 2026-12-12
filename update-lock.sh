#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 2 ]]; then
  echo "Usage: $0 <GUI-version> <Flatpak-tag> (for example 0.1.0 v2.16.8)" >&2
  exit 2
fi
gh workflow run update-lock.yml --repo cdswindell/PyCab-Flatpak --ref master \
  -f "gui_version=$1" -f "flatpak_tag=$2"
echo "Download the requirements-lock artifact containing both lock and release-inputs.json, then test the bundle."
