#!/usr/bin/env bash
# Builds the add-on, puts it into a Blender with settings of its own, and tries everything with a free body.
#
#   ./test.sh [BODY.glb] [GAME'S_FILES] [OUT_FOLDER]
#
# With MAKEHUMAN=FOLDER it tries a closet of free bodies, too. The folder has shapes and assets, see CLAUDE.md.
# Your own Blender isn't touched. OUT_FOLDER keeps the result to look at.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
BLENDER="${BLENDER:-blender}"
BODY="${1:-../and-so-they-did/game/people/nora.glb}" GAME="${2:-../and-so-they-did/content}" OUT="${3:-$HOME/.cache/people_exporter_test}"
./build.sh
PROFILE="$(mktemp -d "${TMPDIR:-/tmp}/people-exporter.XXXXXX")"
trap 'rm -rf "$PROFILE"' EXIT
mkdir -p "$OUT"
"$BLENDER" -b --factory-startup --python-exit-code 1 --python tests/free_figure.py -- "$BODY" "$OUT/free_figure.glb" > "$OUT/free_figure.log" 2>&1 &
export BLENDER_USER_RESOURCES="$PROFILE"
"$BLENDER" --command extension install-file -r user_default --enable dist/people_exporter-*.zip
failed=0
"$BLENDER" -b --python-exit-code 1 --python tests/addon.py -- "$BODY" "$GAME" "$OUT/addon" > "$OUT/addon.log" 2>&1 || failed=1
wait $! || failed=1
if [ -n "${MAKEHUMAN:-}" ]; then
  "$BLENDER" -b --factory-startup --python-exit-code 1 --python tests/free_closet.py -- "$GAME/../tools/people" "$MAKEHUMAN" "$OUT/closet" quick > "$OUT/free_closet.log" 2>&1 || failed=1
  grep -hE "CLOSET OK|Error|assert" "$OUT/free_closet.log" || true
fi
grep -hE "EXPORT|OK$|Error|assert|^refused" "$OUT/free_figure.log" "$OUT/addon.log" || true
exit $failed
