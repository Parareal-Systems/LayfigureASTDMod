#!/usr/bin/env bash
# Builds the add-on for Blender: dist/people_exporter-VERSION.zip
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
BLENDER="${BLENDER:-blender}"
find people_exporter -name __pycache__ -prune -exec rm -rf {} +
mkdir -p dist
rm -f dist/people_exporter-*.zip
"$BLENDER" --factory-startup --command extension build --source-dir people_exporter --output-dir dist
"$BLENDER" --factory-startup --command extension validate dist/people_exporter-*.zip
echo "Install: Blender > Preferences > Get Extensions > Install from Disk"
