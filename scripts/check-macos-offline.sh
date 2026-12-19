#!/bin/bash
# Reproducible offline checks on Apple Silicon with Rosetta; no game launch.
set -euo pipefail
cd "$(dirname "$0")/.."
build=$(mktemp -d "${TMPDIR:-/tmp}/ck2-audit.XXXXXX")
trap 'rm -rf "$build"' EXIT
python3 scripts/test_macos_mod_audit.py
python3 -B scripts/test_macos_baseline.py
cmake -S macos/audit -B "$build" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_OSX_ARCHITECTURES='arm64;x86_64'
cmake --build "$build"
ctest --test-dir "$build" --output-on-failure
for cpu in arm64 x86_64; do
  bin="$build/audit-$cpu"
  lipo "$build/ck2-audit" -thin "$cpu" -output "$bin"
  echo "Testing $cpu"
  for test in decode boundaries font layout; do
    "$bin" "$test"
  done
  if [[ $# -gt 0 ]]; then
    python3 scripts/verify-macos-audit.py "$bin" "$1"
  fi
done
