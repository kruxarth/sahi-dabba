#!/bin/bash
# Contact sheets for photos fetched by refetch_commons.py (files 16 and up), each tile labelled with its file number.
set -e
cd "$(dirname "$0")/../../raw/commons"
mkdir -p sheets2
items=(veg_peels tea_leaves tea_bag bones dry_leaves milk_pouch tin_can tetra_pak chips_packet disposable_plate clothes footwear ceramic blister_pack sachet phone power_bank cables face_mask pesticide gadgets)
n=0; batch=()
flush() {
  [ ${#batch[@]} -eq 0 ] && return
  rows=()
  for it in "${batch[@]}"; do
    files=()
    for f in $(find "$it" -name '*.jpg' | sort); do b=$(basename "$f" .jpg); [ "$((10#$b))" -ge 16 ] && files+=("$f"); done
    [ ${#files[@]} -eq 0 ] && continue
    montage -label '%t' "${files[@]}" -thumbnail 120x120^ -gravity center -extent 120x120 -tile 16x1 -geometry +2+2 -background white -pointsize 14 "sheets2/row_$it.png"
    convert "sheets2/row_$it.png" -gravity west -background '#ffe066' -splice 150x0 -pointsize 15 -annotate +6+0 "$it" "sheets2/row_$it.png"
    rows+=("sheets2/row_$it.png")
  done
  convert "${rows[@]}" -append "sheets2/more_$(printf %02d $n).jpg"
  rm -f "${rows[@]}"; n=$((n+1)); batch=()
}
for it in "${items[@]}"; do batch+=("$it"); [ ${#batch[@]} -eq 5 ] && flush; done
flush
ls sheets2
