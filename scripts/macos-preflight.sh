#!/bin/bash
set -u
cd "$(dirname "$0")/.." || exit 1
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
if [ -f "$game" ]; then
  echo '--- P1 game binary'
  probe file "$game"
  probe shasum -a 256 "$game"
  probe otool -hv "$game"
  probe otool -L "$game"
  probe codesign -dv --verbose=2 "$game"
  echo '--- bundle version (not necessarily game version)'
  probe /usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$(dirname "$game")/../Info.plist"
else
  echo '[WARN] CK2 binary not found; supply absolute binary path in VS Code task prompt'
  fail=1
fi
echo 'P0 full branch/source audit: PENDING'
echo 'P1 game version/ABI validation: PENDING'
echo "Probe warning flag: $fail"
echo '=== CK2 P0/P1 REPORT END ==='
exit "$fail"
