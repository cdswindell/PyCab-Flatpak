#!/usr/bin/env bash
# Build both development sources on GitHub and download the verified bundle.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
command -v gh >/dev/null 2>&1 || { echo "ERROR: GitHub CLI (gh) is required." >&2; exit 1; }
gh auth status >/dev/null || { echo "ERROR: Run gh auth login first." >&2; exit 1; }

PYCAB_REF="${PYCAB_REF:-master}"
PYLEGACY_REF="${PYLEGACY_REF:-master}"
GUI_REF="${GUI_REF:-master}"
REPO="cdswindell/PyCab-Flatpak"
WORKFLOW="build-development.yml"
REQUEST_ID="pycab-$(date -u +%Y%m%dT%H%M%SZ)-$$-$RANDOM-$RANDOM"

echo "Starting development build (Flatpak: $PYCAB_REF; PyCab-Qt: $GUI_REF; PyTrain: $PYLEGACY_REF)..."
DISPATCH_OUTPUT="$(gh workflow run "$WORKFLOW" --repo "$REPO" --ref "$PYCAB_REF" \
  -f "pycab_ref=$PYCAB_REF" -f "pylegacy_ref=$PYLEGACY_REF" -f "gui_ref=$GUI_REF" \
  -f "request_id=$REQUEST_ID")"
printf '%s\n' "$DISPATCH_OUTPUT"
# Recent gh versions return the dispatched run URL. Older versions can locate
# only our unique run-name, never a different concurrently dispatched build.
RUN_ID=""
RUN_URL_PATTERN="^https://github\.com/$REPO/actions/runs/([0-9]+)\$"
while IFS= read -r line; do
  if [[ "$line" =~ $RUN_URL_PATTERN ]]; then
    [[ -z "$RUN_ID" ]] || { echo "ERROR: Dispatch returned multiple run URLs." >&2; exit 1; }
    RUN_ID="${BASH_REMATCH[1]}"
  fi
done <<< "$DISPATCH_OUTPUT"
if [[ -z "$RUN_ID" ]]; then
  echo "Waiting for the dispatched workflow to appear..."
  for attempt in {1..30}; do
    RUN_ID="$(gh run list --repo "$REPO" --workflow "$WORKFLOW" --event workflow_dispatch \
      --limit 100 --json databaseId,displayTitle \
      --jq "[.[] | select(.displayTitle == \"Development Flatpak $REQUEST_ID\")] | if length == 1 then .[0].databaseId else empty end")"
    [[ -n "$RUN_ID" ]] && break
    sleep 2
  done
fi
[[ "$RUN_ID" =~ ^[0-9]+$ ]] || { echo "ERROR: Could not identify the dispatched workflow run." >&2; exit 1; }

echo "Watching GitHub Actions run $RUN_ID..."
gh run watch "$RUN_ID" --repo "$REPO" --exit-status
ARTIFACT="$(gh api "repos/$REPO/actions/runs/$RUN_ID/artifacts" \
  --jq '[.artifacts[] | select(.expired == false and (.name | startswith("PyCab-development-v"))) | .name] | if length == 1 then .[0] else error("Expected exactly one development bundle artifact") end')"

STAGING="$(mktemp -d "$ROOT/.pycab-development.XXXXXX")"
INSTALLING=0
cleanup() {
  local status=$?
  local restore_failed=0
  if [[ "$INSTALLING" == 1 ]]; then
    for name in PyCab.flatpak PyCab.flatpak.sha256 requirements-lock.txt release-inputs.json; do
      if [[ -f "$STAGING/previous/$name" ]]; then
        if ! mv -f "$STAGING/previous/$name" "$ROOT/dist/$name"; then
          echo "ERROR: Could not restore dist/$name" >&2
          restore_failed=1
        fi
      elif [[ ! -e "$STAGING/present/$name" && -e "$STAGING/changed/$name" ]]; then
        rm -f "$ROOT/dist/$name"
      fi
    done
  fi
  if [[ "$restore_failed" == 1 ]]; then
    echo "ERROR: Previous output files retained in $STAGING/previous for recovery." >&2
  else
    rm -rf "$STAGING"
  fi
  exit "$status"
}
trap cleanup EXIT
DOWNLOAD="$STAGING/download"
READY="$STAGING/ready"
mkdir -p "$READY"
echo "Downloading $ARTIFACT..."
gh run download "$RUN_ID" --repo "$REPO" --name "$ARTIFACT" --dir "$DOWNLOAD"
# upload-artifact preserves the common-root layout: bundle files are under dist/.
for name in PyCab.flatpak PyCab.flatpak.sha256; do
  [[ -f "$DOWNLOAD/dist/$name" && ! -L "$DOWNLOAD/dist/$name" ]] || { echo "ERROR: Missing artifact dist/$name" >&2; exit 1; }
  cp "$DOWNLOAD/dist/$name" "$READY/$name"
done
for name in requirements-lock.txt release-inputs.json; do
  [[ -f "$DOWNLOAD/$name" && ! -L "$DOWNLOAD/$name" ]] || { echo "ERROR: Missing artifact $name" >&2; exit 1; }
  cp "$DOWNLOAD/$name" "$READY/$name"
done
python3 - "$READY" <<'PY'
import hashlib
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
checksum = (root / "PyCab.flatpak.sha256").read_text()
match = re.fullmatch(r"([0-9a-fA-F]{64}) [ *]PyCab\.flatpak\n?", checksum)
if match is None:
    raise SystemExit("ERROR: Invalid development bundle checksum file")
digest = hashlib.sha256()
with (root / "PyCab.flatpak").open("rb") as bundle:
    for block in iter(lambda: bundle.read(1024 * 1024), b""):
        digest.update(block)
actual = digest.hexdigest()
if actual != match.group(1).lower():
    raise SystemExit("ERROR: Development bundle checksum verification failed")
PY
# Replace only this helper's four outputs; production installers and other dist
# contents belong to the user. Roll back owned outputs if any installation fails.
[[ ! -L "$ROOT/dist" ]] || { echo "ERROR: dist must not be a symbolic link." >&2; exit 1; }
mkdir -p "$ROOT/dist" "$STAGING/previous" "$STAGING/present" "$STAGING/changed"
for name in PyCab.flatpak PyCab.flatpak.sha256 requirements-lock.txt release-inputs.json; do
  if [[ -e "$ROOT/dist/$name" || -L "$ROOT/dist/$name" ]]; then
    [[ -f "$ROOT/dist/$name" && ! -L "$ROOT/dist/$name" ]] || { echo "ERROR: dist/$name must be a regular file." >&2; exit 1; }
    touch "$STAGING/present/$name"
  fi
done
INSTALLING=1
for name in PyCab.flatpak PyCab.flatpak.sha256 requirements-lock.txt release-inputs.json; do
  touch "$STAGING/changed/$name"
  if [[ -e "$STAGING/present/$name" ]]; then
    mv "$ROOT/dist/$name" "$STAGING/previous/$name"
  fi
  mv "$READY/$name" "$ROOT/dist/$name"
done
INSTALLING=0

echo "Verified development Flatpak downloaded:"
ls -lh "$ROOT/dist/PyCab.flatpak" "$ROOT/dist/PyCab.flatpak.sha256"
echo "Copy to Deck: scp dist/PyCab.flatpak deck@steamdeck:~/"
