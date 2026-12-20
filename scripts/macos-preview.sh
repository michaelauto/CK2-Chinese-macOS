#!/bin/bash
# Opt-in, temporary diagnostic. Does not enable the mod or change game files.
set -euo pipefail
cd "$(dirname "$0")/.."
game="$HOME/Library/Application Support/Steam/steamapps/common/Crusader Kings II"
zip="$HOME/Documents/Paradox Interactive/Crusader Kings II/mod/ck2_chinese.zip"
bin=./ck2.app/Contents/MacOS/ck2
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mode=off
bank=0
case "${1:-}" in
    --screen) mode=panel ;;
    --bank|--game-bank) bank=1 ;;
    --triangles) mode=triangles ;;
    --gpu) mode=gpu ;;
esac
clang++ -DCK2_SCREEN -fobjc-arc -framework Cocoa -framework OpenGL macos/probe/screen.mm -std=c++17 -arch x86_64 -fvisibility=hidden -dynamiclib macos/probe/probe.cpp -o "$tmp/probe.dylib"
python3 - "$zip" "$tmp" "$bank" <<'PY'
from pathlib import Path
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    full = sys.argv[3] == '1'
    names = ['16','14','18','24','decorative','map'] if full else ['16']
    files = [(z.getinfo(f'gfx/fonts/zh-hans-{n}.{ext}'), f'zh-hans-{n}.{ext}')
             for n in names for ext in ('dds','fnt')]
    if full:
        csv = [i for i in z.infolist() if i.filename.lower().startswith('localisation/')
               and i.filename.lower().endswith('.csv')]
        if len(csv) != 91:
            raise ValueError('unexpected localisation set')
        files.extend((item, f'csv-{i}') for i,item in enumerate(csv))
    if sum(i.file_size for i,_ in files) > 128*1024*1024:
        raise ValueError('oversized package')
    for item, name in files:
        if not 0 < item.file_size <= 64*1024*1024:
            raise ValueError('invalid asset size')
        (Path(sys.argv[2]) / name).write_bytes(z.read(item))
PY
run() {
    local -a rc
    set +e
    arch -x86_64 /usr/bin/env CK2_PROBE_BANK="$bank" CK2_PROBE_SCREEN="$mode" CK2_PROBE_FONTS=1 CK2_PROBE_PREVIEW="$tmp" DYLD_INSERT_LIBRARIES="$tmp/probe.dylib" "$1" 2>&1 |
        awk '/^CK2_(FONT_SYMBOL|PROBE_|PREVIEW|GPU|SCREEN|BANK)/{print;fflush()}'
    rc=("${PIPESTATUS[@]}")
    set -e
    printf 'CK2_EXIT host=%s filter=%s\n' "${rc[0]}" "${rc[1]}"
    if [[ ${rc[0]} != 0 ]]; then return "${rc[0]}"; fi
    return "${rc[1]}"
}
case "${1:-}" in
    --game|--screen|--triangles|--game-bank)
        cd "$game"
        [[ $(shasum -a 256 "$bin" | cut -d' ' -f1) == d7674207d5698dae32c7e1d545192124f1aff33ca3d79d9384e940331039386f ]] || exit 1
        if pgrep -x ck2; then echo "CK2 already running"; exit 1; else [[ $? == 1 ]] || exit 1; fi
        run "$bin" ;;
    ""|--gpu|--bank)
        echo 'int main() {}' | clang++ -x c++ -arch x86_64 - -o "$tmp/host"
        run "$tmp/host" | tee "$tmp/log"
        grep -q 'cpu=64x16 sha256=' "$tmp/log"
        if [[ "$bank" == 1 ]]; then
            grep -q '^CK2_BANK ready faces=6 csv=91 ' "$tmp/log"
            grep -qx 'CK2_BANK released' "$tmp/log"
        fi
        if [[ "$mode" == gpu ]]; then
            grep -qx 'CK2_GPU roundtrip=pass' "$tmp/log"
            grep -qx 'CK2_GPU FBO=1 vertices=30 alpha_mismatches=0 GL_error=0 restored=1' "$tmp/log"
            clang++ -std=c++17 -arch x86_64 -O2 -framework OpenGL macos/audit/gpu.cpp -o "$tmp/renderer"
            "$tmp/renderer" "$tmp/zh-hans-16.fnt" "$tmp/zh-hans-16.dds"
        fi
        printf 'invalid' > "$tmp/zh-hans-16.dds"
        run "$tmp/host" > "$tmp/rejected"
        grep -qx 'CK2_PREVIEW skipped' "$tmp/rejected"
        grep -q '^CK2_PROBE_UNLOADED' "$tmp/rejected" ;;
    *) exit 2 ;;
esac
