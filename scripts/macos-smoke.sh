#!/bin/bash
# Read-only game inspection; smoke test uses only our own executable.
set -u
cd "$(dirname "$0")/.." || exit 1
tmp=$(mktemp -d "${TMPDIR:-/tmp}/ck2-smoke.XXXXXX") || exit 1
trap 'rm -rf "$tmp"' EXIT
echo '--- T16-T19 x86_64 smoke test'
set -e
arch -x86_64 /usr/bin/true
cat > "$tmp/probe.cpp" <<'EOF'
#include <cstdio>
__attribute__((constructor)) static void loaded() {
    std::puts("CK2_SMOKE_DYLIB_LOADED");
}
EOF
cat > "$tmp/main.cpp" <<'EOF'
#include <cstdio>
int main() { std::puts("CK2_SMOKE_MAIN"); return 0; }
EOF
clang++ -arch x86_64 -dynamiclib "$tmp/probe.cpp" -o "$tmp/probe.dylib"
clang++ -arch x86_64 "$tmp/main.cpp" -o "$tmp/main"
file "$tmp/main" "$tmp/probe.dylib"
arch -x86_64 "$tmp/main"
output=$(arch -x86_64 /usr/bin/env DYLD_INSERT_LIBRARIES="$tmp/probe.dylib" "$tmp/main")
printf '%s\n' "$output"
grep -qx CK2_SMOKE_DYLIB_LOADED <<< "$output"
grep -qx CK2_SMOKE_MAIN <<< "$output"
echo 'T16-T19 PASS (standalone only)'
