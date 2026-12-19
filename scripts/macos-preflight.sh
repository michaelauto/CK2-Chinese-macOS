#!/bin/bash
set -u
cd "$(dirname "$0")/.." || exit 1
report=$(mktemp -d "${TMPDIR:-/tmp}/ck2-report.XXXXXX") || exit 1
echo "Report directory: $report"
exec > >(tee "$report/preflight.log") 2>&1
echo '=== CK2 P0/P1 REPORT BEGIN ==='
date -u
git rev-parse HEAD
uname -sm
fail=0
probe() { echo "--- $*"; "$@" 2>&1 || { echo '[WARN] probe failed'; fail=1; }; }
probe sw_vers
probe xcode-select -p
probe clang --version
probe cmake --version
probe python3 --version
probe sysctl -n hw.optional.arm64
if command -v gh >/dev/null; then
  echo '--- P0 direct forks (inventory only)'
  probe gh api --paginate 'repos/matanki-saito/CK2dll/forks?per_page=100' --jq '.[] | [.full_name,.default_branch,.pushed_at] | @tsv'
else
  echo '[WARN] gh missing; fork inventory deferred'
  fail=1
fi
probe git ls-remote https://github.com/PoXiao-zero/eu4dll_mac.git HEAD
game="${1:-${CK2_BINARY:-$HOME/Library/Application Support/Steam/steamapps/common/Crusader Kings II/ck2.app/Contents/MacOS/ck2}}"
if [ -d "$game" ]; then
  for candidate in "$game/Crusader Kings II/ck2.app/Contents/MacOS/ck2" "$game/ck2.app/Contents/MacOS/ck2" "$game/Contents/MacOS/ck2" "$game/ck2"; do
    if [ -f "$candidate" ]; then game="$candidate"; break; fi
  done
fi
if [ -f "$game" ]; then
  echo '--- P1 game binary'
  probe file "$game"
  probe python3 scripts/macos_baseline.py "$game"
  probe shasum -a 256 "$game"
  probe otool -hv "$game"
  probe otool -L "$game"
  echo '--- code signature (informational)'
  codesign -dv --verbose=2 "$game" 2>&1 || true
  echo '--- Mach-O segments'
  otool -l "$game" | awk '/cmd LC_SEGMENT_64/{show=1;next} show && /segname|vmaddr|vmsize|fileoff|filesize/{print} show && /nsects/{show=0}'
  echo '--- symbol sample (first 60 defined symbols)'
  nm -U "$game" 2>&1 | head -n 60
  probe /bin/bash scripts/macos-symbols.sh "$game" "$report"
  echo '--- bundle version (not necessarily game version)'
  probe /usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$(dirname "$game")/../Info.plist"
else
  echo '[WARN] CK2 binary not found; supply absolute binary path in VS Code task prompt'
  fail=1
fi
probe /bin/bash scripts/macos-smoke.sh
echo 'P0 full branch/source audit: PENDING'
echo 'P1 runtime ABI and game probe validation: PENDING'
echo "Probe warning flag: $fail"
echo '=== CK2 P0/P1 REPORT END ==='
exit "$fail"
