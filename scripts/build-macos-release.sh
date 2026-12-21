#!/bin/bash
# Build in a fresh directory: never package local game or MOD files.
set -euo pipefail
cd "$(dirname "$0")/.."
build=$(mktemp -d "${TMPDIR:-/tmp}/ck2-release.XXXXXX")
export PYINSTALLER_CONFIG_DIR="$build/cache"
python3 -m PyInstaller --onedir --name CK2Chinese --log-level WARN \
    --distpath "$build" --workpath "$build/work" --specpath "$build" \
    --add-data "$PWD/scripts/macos-mod-audit.py:." scripts/macos-native-menu.py
out="$build/CK2Chinese"
mkdir "$out/native"
PYTHONPATH=scripts python3 -B -c 'from pathlib import Path; from ck2_chinese import build_native; import sys; build_native(Path(sys.argv[1]))' "$out/native"
cp LICENSE README.md RELEASE_NOTES.md launcher.command "$out/"
ditto -c -k --keepParent "$out" "$build/CK2-Chinese-macOS-arm64.zip"
echo "$build/CK2-Chinese-macOS-arm64.zip"
