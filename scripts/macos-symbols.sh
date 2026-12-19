#!/bin/bash
set -eu
set -o pipefail
game="$1"
out="$2"
mkdir -p "$out"
nm -U "$game" > "$out/symbols.raw.txt"
# Mach-O adds one leading underscore to C/C++ external names.
sed -E 's/^(.*[[:space:]])__Z/\1_Z/' "$out/symbols.raw.txt" | c++filt > "$out/symbols.demangled.txt"
otool -l "$game" > "$out/load-commands.txt"
echo '--- T26-T27 defined symbols'
wc -l "$out/symbols.raw.txt"
echo '--- T28-T30 candidate symbols (heuristic, not verified hook targets)'
for pattern in 'font|glyph|kerning' 'render.*text|draw.*text|text.*draw|text.*render|tooltip|localis|localiz' 'utf8|utf16|unicode|multibyte|wstring|textinput|text_input'; do
  echo "--- pattern: $pattern"
  grep -Ei "$pattern" "$out/symbols.demangled.txt" > "$out/candidates.tmp" || true
  wc -l "$out/candidates.tmp"
  head -n 80 "$out/candidates.tmp"
  cat "$out/candidates.tmp" >> "$out/candidates.txt"
done
rm "$out/candidates.tmp"
echo '--- T31 sections'
awk '/^Section$/{s=1;next} s && /sectname|segname|addr |size |offset /{print} s && /flags /{s=0}' "$out/load-commands.txt"
echo '--- T32 Steam manifest'
manifest="$(dirname "$game")/../../../../../appmanifest_203770.acf"
if [ -f "$manifest" ]; then
  grep -Ei '"(appid|name|buildid|installdir)"' "$manifest" || true
else
  echo '[INFO] Steam manifest not found at expected path'
fi
echo 'T26-T32 inspection complete; candidates require manual validation'
