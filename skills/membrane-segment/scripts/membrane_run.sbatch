#!/bin/bash
#SBATCH --job-name=membrane
#SBATCH --nodes=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
# membrane_run.sbatch - membrane masks for a set of tomograms with membrain-lite, plus pick-to-membrane distances.
# Submit: TOMOS=<dir> OUT=<dir> [...] cryoet_submit gpu 1 01:00:00 <skill>/scripts/membrane_run.sbatch
#   TOMOS     folder with deconvolved tomograms (*.mrc), or a quoted glob                                  (required)
#   OUT       output folder; keep one per tomogram set and settings                                        (required)
#   SERIES    only these tilt series, e.g. "TS_001 TS_002" (default: all in TOMOS)
#   PICKS     particle STAR or CSV, coordinates in pixels from the corner of the full tomogram, with a tomogram name
#   PICKS_APIX  pixel size of the pick coordinates, if it is not the tomogram's
#   NORMALIZED=1  the STAR holds 0-1 coordinates (WarpTools template matching): converted to pixels in OUT first
#   LIGHT=1   density is bright in these tomograms (decide by looking at them, never from a warning)
#   THRESHOLD, ZRANGE="Z0 Z1", APIX, FULL_RES=1, PROB=1, OVERWRITE=1   passed on (membrain-lite segment --help)
#   DEVICE=cpu  no GPU (about 0.5-1.5 min per tomogram on 8 cores; submit with: cryoet_submit cpu 0 ...)
#   DRY_RUN=1 print the command and stop (run it with bash)
# Run the same command again to continue, or with a new PICKS: finished masks are reused. It writes masks and pictures,
# then check.txt (which pictures to look at) and, with PICKS, distance_report.{txt,json,png}. It removes no picks.
set -o pipefail
LIB="${CRYOET_LIB:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_lib}"; S="$LIB/.."
source "$LIB/cryoet_config.sh" || exit 2
[ -x "${MEMBRAIN_LITE_BIN:-}" ] || { echo "ERROR: membrain-lite is not installed (MEMBRAIN_LITE_BIN empty or not executable): install_membrain_lite.sh" >&2; exit 3; }
cryoet_require CRYOET_PYTHON || exit 3
[ -n "${TOMOS:-}" ] && [ -n "${OUT:-}" ] || { echo "ERROR: TOMOS and OUT are required" >&2; exit 2; }
if [ -d "$TOMOS" ]; then tomos=("$TOMOS"/*.mrc); else tomos=($TOMOS); fi
[ -f "${tomos[0]}" ] || { echo "ERROR: no .mrc files in $TOMOS" >&2; exit 2; }
if [ -n "${SERIES:-}" ]; then
  keep=(); for s in $SERIES; do n=${#keep[@]}
    for t in "${tomos[@]}"; do b="$(basename "$t" .mrc)"; [[ "$b" = "$s" || "$b" =~ ^"$s"_[0-9.]+Apx$ ]] && keep+=("$t"); done
    [ ${#keep[@]} -gt $n ] || { echo "ERROR: no tomogram for series $s in $TOMOS" >&2; exit 2; }
  done; tomos=("${keep[@]}")
fi
dev="${DEVICE:-cuda}"   # explicit: without it a job on a broken GPU would quietly crawl on the CPU
case "$OUT" in /*) ;; *) OUT="$PWD/$OUT" ;; esac
picks="${PICKS:-}"; [ -z "$picks" ] || [ -f "$picks" ] || { echo "ERROR: PICKS not found: $picks" >&2; exit 2; }
T=("$CRYOET_PYTHON" "$S/membrane_tools.py")
if [ -n "$picks" ] && [ "${NORMALIZED:-0}" = 1 ]; then
  picks="$OUT/picks_pixels.star"
  [ "${DRY_RUN:-0}" = 1 ] || { mkdir -p "$OUT" && "${T[@]}" pixels "$PICKS" --tomos "${tomos[@]}" --out "$picks"; } || exit 2
elif [ -n "$picks" ] && [ "${DRY_RUN:-0}" != 1 ]; then "${T[@]}" pixels "$picks" --check || exit 2
fi
a=(segment "${tomos[@]}" --out "$OUT" --png --device "$dev")
[ -n "$picks" ] && a+=(--picks "$picks")
[ -n "${PICKS_APIX:-}" ] && a+=(--picks-apix "$PICKS_APIX")
[ "${LIGHT:-0}" = 1 ] && a+=(--light)
[ -n "${THRESHOLD:-}" ] && a+=(--threshold "$THRESHOLD")
[ -n "${ZRANGE:-}" ] && a+=(--zrange $ZRANGE)
[ -n "${APIX:-}" ] && a+=(--apix "$APIX")
[ "${FULL_RES:-0}" = 1 ] && a+=(--full-res)
[ "${PROB:-0}" = 1 ] && a+=(--prob)
[ "${OVERWRITE:-0}" = 1 ] && a+=(--overwrite)
v="$(cat "$(dirname "$(dirname "$MEMBRAIN_LITE_BIN")")/VERSION" 2>/dev/null | grep -E '^(commit|describe)=' | tr '\n' ' ')"
echo "membrain-lite ${v:-version not recorded}| ${#tomos[@]} tomograms | device $dev | host $(hostname) | job ${SLURM_JOB_ID:-local $$}"
echo "+ $MEMBRAIN_LITE_BIN ${a[*]}"
[ "${DRY_RUN:-0}" = 1 ] && exit 0
mkdir -p "$OUT" || exit 1
t0=$SECONDS; "$MEMBRAIN_LITE_BIN" "${a[@]}"; rc=$?
[ $rc = 0 ] || { echo "ERROR: membrain-lite stopped with code $rc (run the same command again to continue)" >&2; exit $rc; }
echo "segmentation: $((SECONDS - t0)) s for ${#tomos[@]} tomograms (finished ones are skipped)"
"${T[@]}" check "$OUT" | tee "$OUT/check.txt" || exit 1
px=(--tomo "${tomos[0]}"); [ -n "${PICKS_APIX:-${APIX:-}}" ] && px=(--picks-apix "${PICKS_APIX:-$APIX}")
if [ -n "$picks" ]; then "${T[@]}" report "$OUT" "${px[@]}" | tee "$OUT/distance_report.txt" || exit 1; fi
echo "MEMBRANE_DONE"
