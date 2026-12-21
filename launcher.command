#!/bin/bash
# Steam appends the original command. Never evaluate it or forward it to CK2.
set -eu
cd "$(dirname "$0")"
args=(--chinese --game)
if [[ -f ./native/workshop-only || ${1:-} == --workshop ]]; then args=(--workshop --game); fi
if [[ ${1:-} == --review ]]; then args=(--review --game); fi
if [[ ${1:-} == --no-sup || ${2:-} == --no-sup ]]; then args+=(--no-sup); fi
if [[ ${1:-} == --launcher || ${2:-} == --launcher ]]; then args+=(--launcher); fi
if [[ -x ./CK2Chinese && -f ./CK2Chinese ]]; then
    runner=(./CK2Chinese)
else
    runner=(python3 -B scripts/macos-native-menu.py)
fi
log="$HOME/Library/Logs/CK2Chinese.log"
mkdir -p "$(dirname "$log")"
echo "正在准备中文游戏，请勿关闭窗口。日志：$log"
exec "${runner[@]}" "${args[@]}" >"$log" 2>&1
