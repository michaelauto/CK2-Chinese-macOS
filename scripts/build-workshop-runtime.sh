#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
build=$(mktemp -d "${TMPDIR:-/tmp}/ck2-runtime.XXXXXX")
out="$build/CK2Chinese"
mkdir -p "$out/native" "$out/scripts"
clang++ -std=c++17 -O2 -arch arm64 macos/chinese/test.cpp -o "$out/native/check-arm64"
clang++ -std=c++17 -O2 -arch x86_64 -dynamiclib -fvisibility=hidden -framework OpenGL macos/chinese/render.cpp -o "$out/native/chinese.dylib"
touch "$out/native/workshop-only"
cp LICENSE launcher.command docs/WORKSHOP-INSTALL.txt "$out/"
cp scripts/{macos-native-menu,ck2_workshop,ck2_registry,ck2_settings,ck2_wrap}.py "$out/scripts/"
ditto -c -k --keepParent "$out" "$build/CK2-Workshop-runtime.zip"
echo "$build/CK2-Workshop-runtime.zip"
