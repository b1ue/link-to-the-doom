#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IWAD="$ROOT/build/iwads/freedoom2.wad"
PK3="$ROOT/dist/link-to-the-doom.pk3"
APPIMAGE="$ROOT/build/engine/uzdoom.AppImage"

if [ ! -f "$PK3" ]; then
    echo "PK3 not found — building from ROM first..."
    "$ROOT/.venv/bin/python" "$ROOT/build.py"
fi

if [ ! -f "$IWAD" ]; then
    echo "Error: Freedoom Phase 2 IWAD missing at $IWAD"
    exit 1
fi

COMMON_ARGS=(-iwad "$IWAD" -file "$PK3" +gl_texture_filter 0 +cl_capfps false "$@")

if [ -x "$APPIMAGE" ]; then
    exec "$APPIMAGE" --appimage-extract-and-run "${COMMON_ARGS[@]}"
elif command -v gzdoom >/dev/null 2>&1; then
    exec gzdoom "${COMMON_ARGS[@]}"
elif command -v uzdoom >/dev/null 2>&1; then
    exec uzdoom "${COMMON_ARGS[@]}"
elif flatpak info org.zdoom.UZDoom >/dev/null 2>&1; then
    exec flatpak run --filesystem="$ROOT" org.zdoom.UZDoom "${COMMON_ARGS[@]}"
else
    echo "Could not find GZDoom/UZDoom! Run build or download UZDoom AppImage to $APPIMAGE."
    exit 1
fi
