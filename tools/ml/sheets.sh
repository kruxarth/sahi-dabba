#!/bin/bash
# Contact sheets for reviewing the Commons candidates: one row per item, tiles numbered 00..15.
set -e
cd "$(dirname "$0")/../../raw/commons"
mkdir -p sheets
items=($(python3 -c "import json; print(' '.join(json.load(open('candidates.json')).keys()))" 2>/dev/null || ls -d */ | tr -d /))
n=0; batch=()
flush() {
  [ ${#batch[@]} -eq 0 ] && return
  rows=()
  for it in "${batch[@]}"; do
    files=$(find "$it" -name '*.jpg' | sort | head -16)
    montage $files -thumbnail 120x120^ -gravity center -extent 120x120 -tile 16x1 -geometry +2+2 -background white -label '%t' -pointsize 11 "sheets/row_$it.png" 2>/dev/null || true
    convert "sheets/row_$it.png" -gravity west -background '#ffe066' -splice 150x0 -pointsize 15 -annotate +6+0 "$it" "sheets/row_$it.png"
    rows+=("sheets/row_$it.png")
  done
  convert "${rows[@]}" -append "sheets/sheet_$(printf %02d $n).jpg"
  rm -f "${rows[@]}"; n=$((n+1)); batch=()
}
for it in "${items[@]}"; do
  [ -d "$it" ] || continue
  batch+=("$it"); [ ${#batch[@]} -eq 5 ] && flush
done
flush
ls sheets
