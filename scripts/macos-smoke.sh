#!/bin/bash
# Read-only game inspection; smoke test uses only our own executable.
set -u
cd "$(dirname "$0")/.." || exit 1
tmp=$(mktemp -d "${TMPDIR:-/tmp}/ck2-smoke.XXXXXX") || exit 1
trap 'rm -rf "$tmp"' EXIT
echo '--- T16-T19 x86_64 smoke test'
set -e
arch -x86_64 /usr/bin/true
cat > "$tmp/main.cpp" <<'EOF'
#include <cstdio>
struct CBitmapFont { void ParseFontFile(); };
void CBitmapFont::ParseFontFile() {}
int main() { std::puts("CK2_SMOKE_MAIN"); return 0; }
EOF
clang++ -std=c++17 -arch x86_64 -dynamiclib macos/probe/probe.cpp -o "$tmp/probe.dylib"
clang++ -arch x86_64 -Wl,-export_dynamic "$tmp/main.cpp" -o "$tmp/main"
file "$tmp/main" "$tmp/probe.dylib"
arch -x86_64 "$tmp/main"
for round in 1 2 3; do
    arch -x86_64 /usr/bin/env CK2_PROBE_FONTS=0 DYLD_INSERT_LIBRARIES="$tmp/probe.dylib" "$tmp/main" > "$tmp/out" 2> "$tmp/log"
    grep -qx CK2_SMOKE_MAIN "$tmp/out"
    cat "$tmp/log"
    pid=$(sed -nE 's/^CK2_PROBE_LOADED pid=([0-9]+)$/\1/p' "$tmp/log")
    [[ "$pid" =~ ^[0-9]+$ ]]
    printf 'CK2_PROBE_LOADED pid=%s\nCK2_PROBE_UNLOADED pid=%s\n' "$pid" "$pid" | diff - "$tmp/log"
done
arch -x86_64 /usr/bin/env CK2_PROBE_FONTS=1 DYLD_INSERT_LIBRARIES="$tmp/probe.dylib" "$tmp/main" 2> "$tmp/fonts"
cat "$tmp/fonts"
grep -qx 'CK2_FONT_SYMBOL parse=visible' "$tmp/fonts"
for name in width vertices destroy; do
    grep -qx "CK2_FONT_SYMBOL $name=missing" "$tmp/fonts"
done
echo 'T16-T19 PASS (standalone only)'
