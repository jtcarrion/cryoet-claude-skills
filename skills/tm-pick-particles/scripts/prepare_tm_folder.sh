#!/usr/bin/env bash
# prepare_tm_folder.sh - a private WarpTools processing folder for template matching (tm-pick-particles, step 2).
#   bash prepare_tm_folder.sh <source processing dir> <TM processing dir> [--link-tomos <A/px>] [--series "a b"]
# Copies the tilt-series XMLs + processed_items.json (never writes into the source). TM writes matching/ and template/
# there and READS reconstruction/<ts>_<A>Apx.mrc from it. --link-tomos: symlink the source's existing reconstructions
# at that pixel size instead of reconstructing - ONLY if check_contrast.py says they are BRIGHT.
set -euo pipefail
[[ "${1:-}" == -h || "${1:-}" == --help || $# -lt 2 ]] && { sed -n '2,6p' "$0"; exit 0; }
SRC="$(cd "$1" && pwd)"; DST="$2"; mkdir -p "$DST"; DST="$(cd "$DST" && pwd)"
[[ "$SRC" == "$DST" ]] && { echo "ERROR: TM folder must differ from the source processing folder" >&2; exit 1; }
shift 2; LINK=""; SER=""
while (( $# )); do case "$1" in --link-tomos) LINK="${2:?--link-tomos needs the pixel size}"; shift 2;; --series) SER="${2//,/ }"; shift 2;; *) echo "unknown option $1" >&2; exit 1;; esac; done
if [[ -n "$SER" ]]; then XS=(); for s in $SER; do [[ -f "$SRC/$s.xml" ]] || { echo "ERROR: $SRC/$s.xml not found" >&2; exit 1; }; XS+=("$SRC/$s.xml"); done
else XS=("$SRC"/*.xml); [[ -e "${XS[0]}" ]] || { echo "ERROR: no XMLs in $SRC" >&2; exit 1; }; fi
cp -n "${XS[@]}" "$DST"/; [[ -f "$SRC/processed_items.json" ]] && cp -n "$SRC/processed_items.json" "$DST"/
echo "copied ${#XS[@]} XMLs into $DST"
if [[ -n "$LINK" ]]; then
  A=$(printf '%.2f' "$LINK"); mkdir -p "$DST/reconstruction"; k=0
  for f in "$SRC"/reconstruction/*_"${A}"Apx.mrc; do [[ -e "$f" ]] || continue
    if [[ -n "$SER" ]]; then b=$(basename "$f"); [[ " $SER " == *" ${b%_${A}Apx.mrc} "* ]] || continue; fi
    ln -sfn "$f" "$DST/reconstruction/"; k=$((k+1)); done
  echo "linked $k reconstructions at ${A} A/px (make sure check_contrast.py said BRIGHT)"
fi
