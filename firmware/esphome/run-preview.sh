#!/bin/sh
# Build the desktop UI preview, run its scripted demo, and write PNG screenshots to preview-shots/.
# Each run snapshots into a fresh temporary folder (nothing is deleted); the PNGs overwrite the old ones.
set -e
cd "$(dirname "$0")"
# No precompiled header: on the host build it breaks logger_host.cpp ("time" clashes with the datetime component).
ESPHOME_PCH_ENABLE=0 .venv/bin/esphome compile preview.yaml > "${TMPDIR:-/tmp}/thermostat-preview-build.log" 2>&1 || {
  grep -E "error:|Failed" -A4 "${TMPDIR:-/tmp}/thermostat-preview-build.log"; exit 1; }
shots=$(mktemp -d "${TMPDIR:-/tmp}/thermostat-shots.XXXXXX")
mkdir -p preview-shots
ESPHOME_SNAPSHOT_DIR="$shots" .esphome/build/thermostat-preview/.pioenvs/thermostat-preview/program > "$shots/run.log" 2>&1 || true
grep -E "\[E\]" "$shots/run.log" || true
for f in "$shots"/*.bmp; do
  sips -s format png "$f" --out "preview-shots/$(basename "${f%.bmp}").png" > /dev/null
done
ls preview-shots
