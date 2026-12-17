#!/usr/bin/env bash
set -euo pipefail

APP_ID=io.github.cdswindell.PyCab
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$ROOT/repo"
DIST="$ROOT/dist"
DEV_WHEELS="$ROOT/dev-wheels"

cd "$ROOT"
python3 scripts/validate-qt-lock.py
BUILD_STARTED=$SECONDS
phase_start() {
  PHASE_STARTED=$SECONDS
  echo "::group::PyCab phase: $1"
  echo "PHASE START: $1 ($(date -u +%Y-%m-%dT%H:%M:%SZ))"
}
phase_end() {
  local name="$1"
  local elapsed=$((SECONDS - PHASE_STARTED))
  echo "PHASE END: $name (${elapsed}s)"
  echo "::endgroup::"
}
# Optional development override; normal release builds remain pinned to PyPI.
if [[ "${PYCAB_PREBUILT_WHEEL:-0}" != "1" ]]; then
  rm -rf "$DEV_WHEELS"
fi
if [[ -n "${PYCAB_PYLEGACY_SOURCE:-}" || -n "${PYCAB_GUI_SOURCE:-}" ]]; then
  echo "Build both source wheels using build-development.yml; a core-only source override is no longer supported." >&2
  exit 2
fi
if [[ "${PYCAB_PREBUILT_WHEEL:-0}" == "1" ]]; then
  compgen -G "$DEV_WHEELS/*.whl" >/dev/null || { echo "Missing prebuilt Deck wheel" >&2; exit 1; }
fi
mkdir -p "$DEV_WHEELS"
# Embed the exact PyCab release tag (including packaging revision) in the bundle.
# Local builds may supply PYCAB_RELEASE_TAG explicitly.
RELEASE_TAG="${PYCAB_RELEASE_TAG:-${GITHUB_REF_NAME:-}}"
if [[ -z "$RELEASE_TAG" ]]; then
  # Keep the existing local build workflow working without extra arguments.
  RELEASE_TAG="$(python3 -c 'import json; print(json.load(open("release-inputs.json"))["flatpak_tag"])')"
fi
if [[ ! "$RELEASE_TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(\.[0-9]+)?(-[1-9][0-9]*)?(-dev\.[1-9][0-9]*)?$ ]]; then
  echo "ERROR: Set PYCAB_RELEASE_TAG=vX.Y.Z[.R][-N][-dev.M] for local builds." >&2
  exit 2
fi
printf '%s\n' "$RELEASE_TAG" > release-tag
PYTRAIN_VERSION="$(sed -n 's/^pytrain-ogr-nogpio==//p' requirements-lock.txt)"
GUI_VERSION="$(sed -n 's/^pycab-qt-nogpio==//p' requirements-lock.txt)"
printf 'PyCab Release: %s\nPyCab-Qt Version: %s\nPyTrain Version: %s\nPyLegacy Commit: %s\nPyCab-Qt Commit: %s\nPyCab-Flatpak Commit: %s\nFlatpak Runtime: 26.08\nInstallation: User\nPlatform: Steam Deck\n' "$RELEASE_TAG" "$GUI_VERSION" "$PYTRAIN_VERSION" "${PYCAB_PYLEGACY_COMMIT:-pypi}" "${PYCAB_GUI_COMMIT:-pypi}" "${PYCAB_FLATPAK_COMMIT:-pypi}" > build-info
cat release-inputs.json >> build-info
trap 'rm -f "$ROOT/release-tag" "$ROOT/build-info"; rm -rf "$DEV_WHEELS"' EXIT
rm -rf "$REPO" "$DIST"
mkdir -p "$DIST"

if command -v flatpak-builder >/dev/null 2>&1; then
  BUILDER=(flatpak-builder)
else
  BUILDER=(flatpak run org.flatpak.Builder)
fi

# Keep the Flatpak Builder source cache between attempts. A transient source
# download failure should not require re-downloading successful modules.
MAX_ATTEMPTS=3
phase_start "Flatpak Builder (includes module builds and Prune Cache)"
for ((attempt=1; attempt<=MAX_ATTEMPTS; attempt++)); do
  echo "Flatpak build attempt $attempt/$MAX_ATTEMPTS..."
  if "${BUILDER[@]}" \
    --force-clean \
    --repo="$REPO" \
    build-dir \
    "$APP_ID.yml"; then
    break
  fi
  if (( attempt == MAX_ATTEMPTS )); then
    echo "ERROR: Flatpak build failed after $MAX_ATTEMPTS attempts." >&2
    exit 1
  fi
  delay=$((attempt * 30))
  echo "Build failed; retrying in ${delay}s..."
  sleep "$delay"
done

phase_end "Flatpak Builder (includes module builds and Prune Cache)"
# Profile bundle export before changing compression or artifact format.
# GNU time reports CPU utilization and peak RSS so we can distinguish
# CPU-bound compression from I/O or memory pressure on GitHub runners.
phase_start "Flatpak bundle export"
if [[ -x /usr/bin/time ]]; then
  /usr/bin/time -v -o "$DIST/bundle-export-time.txt" \
    flatpak build-bundle "$REPO" "$DIST/PyCab.flatpak" "$APP_ID" master
  echo "Bundle export resource profile:"
  grep -E 'User time|System time|Percent of CPU|Elapsed \(wall clock\)|Maximum resident set size|File system inputs|File system outputs' \
    "$DIST/bundle-export-time.txt" || cat "$DIST/bundle-export-time.txt"
else
  flatpak build-bundle "$REPO" "$DIST/PyCab.flatpak" "$APP_ID" master
fi
phase_end "Flatpak bundle export"
echo "Bundle size: $(du -h "$DIST/PyCab.flatpak" | cut -f1)"
phase_start "SHA-256 checksum"
(cd "$DIST" && sha256sum PyCab.flatpak > PyCab.flatpak.sha256)
phase_end "SHA-256 checksum"
echo "TOTAL build-release.sh elapsed: $((SECONDS - BUILD_STARTED))s"

echo "Created:"
ls -lh "$DIST/PyCab.flatpak" "$DIST/PyCab.flatpak.sha256"
