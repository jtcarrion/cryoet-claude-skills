#!/usr/bin/env bash
# prepare_tm_folder.sh - a private WarpTools processing folder for template matching (tm-pick-particles, step 2).
#   bash prepare_tm_folder.sh <source processing dir> <TM processing dir> [--link-tomos <A/px>]
# Copies the tilt-series XMLs + processed_items.json (never writes into the source). TM writes matching/ and template/
# there and READS reconstruction/<ts>_<A>Apx.mrc from it. --link-tomos: symlink the source's existing reconstructions
# at that pixel size instead of reconstructing - ONLY if check_contrast.py says they are BRIGHT.
set -euo pipefail
[[ "${1:-}" == -h || "${1:-}" == --help || $# -lt 2 ]] && { sed -n '2,6p' "$0"; exit 0; }
SRC="$(cd "$1" && pwd)"; DST="$2"; mkdir -p "$DST"; DST="$(cd "$DST" && pwd)"
[[ "$SRC" == "$DST" ]] && { echo "ERROR: TM folder must differ from the source processing folder" >&2; exit 1; }
n=$(ls "$SRC"/*.xml 2>/dev/null | wc -l); (( n > 0 )) || { echo "ERROR: no XMLs in $SRC" >&2; exit 1; }
cp -n "$SRC"/*.xml "$DST"/; [[ -f "$SRC/processed_items.json" ]] && cp -n "$SRC/processed_items.json" "$DST"/
echo "copied $n XMLs into $DST"
if [[ "${3:-}" == --link-tomos ]]; then
  A=$(printf '%.2f' "${4:?--link-tomos needs the pixel size}"); mkdir -p "$DST/reconstruction"; k=0
  for f in "$SRC"/reconstruction/*_"${A}"Apx.mrc; do [[ -e "$f" ]] || continue; ln -sfn "$f" "$DST/reconstruction/"; k=$((k+1)); done
  echo "linked $k reconstructions at ${A} A/px (make sure check_contrast.py said BRIGHT)"
fi
