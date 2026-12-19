#!/usr/bin/env bash
#SBATCH --job-name=tm_run
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
# =============================================================================
# tm_run.sbatch - WarpTools ts_template_match for a list of runs (target, mirror, nulls, positive control).
# Env: SETTINGS (.settings), TMPROC (private TM processing folder with BRIGHT reconstructions at TOMO_ANGPIX),
#      TOMO_ANGPIX, RUNS (file: one run per line  name|template.mrc|template_angpix|diameter_A|symmetry[|extra flags[|series]]
#      - series: space/comma list for THIS run only, e.g. controls on 3 series and an extra template on 1),
#      optional SERIES ("ts1 ts2", needs TOMOSTAR_DIR), SUBDIV (3 = 7.5 deg), NPEAKS (2000), PEAK_DIST (A; default
#      0.75 x diameter; set it below the 5th percentile of known nearest-neighbour distances for crowded targets),
#      MAX_MISSING (2), DEVICES (default all visible), EXTRA_FLAGS (all runs), CONTRAST_GATE (1 = run
#      check_contrast.py first: stop on DARK, warn on UNCLEAR; REF_STAR + REF_ANGPIX = known positions for
#      gold-free samples; needs CRYOET_PYTHON with numpy).
# Memory: the #SBATCH default (64G) fits ~10 A/px tomograms; give ~12-16x the float32 tomogram size for finer
#      pixel sizes via CRYOET_SBATCH_OPTS="--mem=<GB>G" (a 5 A/px 1600x1600x800 tomogram is 8 GB -> ~128G).
# TIME_BUDGET_MIN: before each run, predict its time from the runs done so far (per tomogram) and skip it if it would
#      exceed the budget - list runs in priority order and set it a few minutes below the walltime.
# DRY_RUN=1: print every WarpTools command (no GPU, no activation, no contrast gate) - show this before submitting.
# Use one TM folder per tomogram pixel size when jobs run concurrently (tm_templates/<name>.mrc is per folder).
# Every run gets its OWN template file name (<TMPROC>/tm_templates/<name>.mrc -> symlink): WarpTools names the
# _corr/_angleid volumes after the template FILE (--override_suffix renames only the STAR), so two runs that share a
# template file overwrite each other's volumes. Outputs: <TMPROC>/matching/<ts>_<A>Apx_<name>.star (coordinates
# normalised 0-1, score = rlnAutopickFigureOfMerit) + <ts>_<A>Apx_<name>_{corr,angleid}.mrc.
# Runs are sequential; each uses all DEVICES across tomograms. Re-running a finished run skips it unless FORCE=1.
# Submit: CRYOET_SBATCH_OPTS="-o <log>/tm_%j.out" SETTINGS=.. TMPROC=.. TOMO_ANGPIX=10 RUNS=runs.txt \
#           cryoet_submit gpu <G> <HH:MM:SS> tm_run.sbatch
# =============================================================================
set -o pipefail
[[ "${1:-}" == -h || "${1:-}" == --help ]] && { sed -n '/^# ====/,/^# ====/p' "$0"; exit 0; }
CRYOET_LIB="${CRYOET_LIB:-$(cd "$(dirname "$0")" && pwd)/_lib}"; source "$CRYOET_LIB/cryoet_config.sh" || exit 2
SCRIPTS="$(cd "$CRYOET_LIB/.." && pwd)"   # NOT dirname $0: under sbatch that is Slurm's spool copy
: "${SETTINGS:?}" "${TMPROC:?}" "${TOMO_ANGPIX:?}" "${RUNS:?}"
APX=$(printf '%.2f' "$TOMO_ANGPIX")
for t in "$TMPROC"/reconstruction/*_"${APX}"Apx.mrc; do [[ -e "$t" ]] || continue
  python3 "$(cd "${CRYOET_LIB:-$(dirname "$0")/_lib}/.." && pwd)/tm_cost.py" --tomo "$t" >/dev/null 2>&1
  if (( $? == 3 )); then echo "ERROR: $(basename "$t") exceeds the cuFFT size limit after Warp's padding (tm_cost.py --tomo $t)" >&2; [[ "${DRY_RUN:-0}" == 1 ]] || exit 4; fi
done
ls "$TMPROC"/reconstruction/*_"${APX}"Apx.mrc >/dev/null 2>&1 \
  || { echo "ERROR: no reconstructions at ${APX} A/px in $TMPROC/reconstruction (recon_for_tm.sbatch)" >&2; [[ "${DRY_RUN:-0}" == 1 ]] || exit 1; }
[[ "${DRY_RUN:-0}" == 1 ]] || { cryoet_activate warp || exit 2; }
NG=$( { nvidia-smi -L 2>/dev/null || true; } | grep -c '^GPU' || true); DEVICES=${DEVICES:-$(seq -s' ' 0 $(( ${NG:-1} > 0 ? NG - 1 : 0 )))}
mkdir -p "$TMPROC/tm_templates" "$TMPROC/logs"; FAILED=0
if [[ "${DRY_RUN:-0}" != 1 && "${CONTRAST_GATE:-1}" == 1 && -n "${CRYOET_PYTHON:-}" ]]; then
  TOMOS=(); if [[ -n "${SERIES:-}" ]]; then for s in ${SERIES//,/ }; do TOMOS+=("$TMPROC/reconstruction/${s}_${APX}Apx.mrc"); done
  else TOMOS=("$TMPROC"/reconstruction/*_"${APX}"Apx.mrc); fi
  REFARGS=(); [[ -n "${REF_STAR:-}" ]] && REFARGS=(--ref "$REF_STAR" --ref-angpix "${REF_ANGPIX:?REF_STAR needs REF_ANGPIX}")
  [[ -f "$SCRIPTS/check_contrast.py" ]] || { echo "CONTRAST GATE: $SCRIPTS/check_contrast.py not found (CRYOET_LIB=$CRYOET_LIB)"; exit 3; }
  "$CRYOET_PYTHON" "$SCRIPTS/check_contrast.py" --tomo "${TOMOS[@]}" "${REFARGS[@]}" --json "$TMPROC/logs/contrast_${APX}.json"; crc=$?
  (( crc == 1 )) && { echo "CONTRAST GATE: DARK tomograms - no matching (CONTRAST_GATE=0 to override)"; exit 3; }
  (( crc == 2 )) && echo "CONTRAST GATE: UNCLEAR (no gold tail; give REF_STAR/REF_ANGPIX) - continuing; the positive control must decide"
fi
echo "=== tm_run ${SLURM_JOB_ID:-local} on $(hostname) $(date) | $TMPROC | ${APX} A/px | devices $DEVICES | series ${SERIES:-all}"
SKV=$(git -C "$SCRIPTS" describe --always --dirty 2>/dev/null || grep -o '"version": *"[^"]*"' "$SCRIPTS/../../../.claude-plugin/plugin.json" 2>/dev/null)
echo "skill: $SCRIPTS (${SKV:-version unknown})"
T_START=$(date +%s); DONE_S=0; DONE_UNITS=0   # TIME_BUDGET_MIN: skip remaining runs that are predicted not to fit
while IFS='|' read -r NAME TPL TAP DIAM SYM EXTRA RSER; do
  [[ -z "${NAME// }" || "$NAME" == \#* ]] && continue
  [[ -s "$TPL" ]] || { echo "[$NAME] ERROR template not found: $TPL"; FAILED=1; continue; }
  RS="${RSER:-${SERIES:-}}"; RS="${RS//,/ }"; RIN=()
  if [[ -n "${RS// }" ]]; then : "${TOMOSTAR_DIR:?a series list needs TOMOSTAR_DIR}"; for s in $RS; do RIN+=("$TOMOSTAR_DIR/$s.tomostar"); done; fi
  if [[ -z "${FORCE:-}" ]]; then
    if [[ -n "${RS// }" ]]; then done_all=1; for s in $RS; do [[ -s "$TMPROC/matching/${s}_${APX}Apx_${NAME}.star" ]] || done_all=0; done
    else done_all=0; ls "$TMPROC"/matching/*_"${APX}"Apx_"$NAME".star >/dev/null 2>&1 && done_all=1; fi
    (( done_all )) && { echo "[$NAME] done before for these series - skip (FORCE=1 to redo)"; continue; }
  fi
  NS=$(wc -w <<< "${RS:-}"); (( NS > 0 )) || NS=$(ls "$TMPROC"/reconstruction/*_"${APX}"Apx.mrc 2>/dev/null | wc -l)
  if [[ -n "${TIME_BUDGET_MIN:-}" ]] && (( DONE_UNITS > 0 )); then
    pred=$(( DONE_S * NS / DONE_UNITS )); used=$(( $(date +%s) - T_START ))
    if (( used + pred > TIME_BUDGET_MIN * 60 )); then echo "[$NAME] SKIPPED: predicted ${pred}s, ${used}s used of ${TIME_BUDGET_MIN} min budget (runs are in priority order)"; continue; fi
  fi
  ln -sfn "$(readlink -f "$TPL")" "$TMPROC/tm_templates/$NAME.mrc"
  PD=${PEAK_DIST:-$(awk -v d="$DIAM" 'BEGIN{printf "%.0f", 0.75*d}')}
  TD=$(cryoet_scratch "tm_$NAME" 2>/dev/null || echo "$TMPROC/tasks_${NAME}_${SLURM_JOB_ID:-$$}"); mkdir -p "$TD"
  BA=$(grep -o -- '--batch_angles [0-9]*' <<< "${EXTRA:-} ${EXTRA_FLAGS:-}" | tail -1 | awk '{print $2}')
  for t in "$TMPROC"/reconstruction/*_"${APX}"Apx.mrc; do [[ -e "$t" ]] || continue
    out=$(python3 "$SCRIPTS/tm_cost.py" --tomo "$t" --batch-angles "${BA:-8}" 2>/dev/null)
    if [[ "$out" == *SAFE_BATCH_ANGLES=* ]]; then
      sb=${out##*SAFE_BATCH_ANGLES=}; sb=${sb%%[^0-9]*}
      echo "[$NAME] batched FFT too large at --batch_angles ${BA:-8} for $(basename "$t"): adding --batch_angles $sb"; EXTRA="${EXTRA:-} --batch_angles $sb"; break
    fi
  done
  t0=$(date +%s); echo "[$NAME] $(basename "$TPL") @ ${TAP} A, diameter $DIAM, $SYM, peak distance $PD, series ${RS:-all} ${EXTRA:-}"
  # shellcheck disable=SC2086
  run_tm() { WarpTools ts_template_match --settings "$SETTINGS" --input_processing "$TMPROC" --output_processing "$TMPROC" \
    ${RIN:+--input_data "${RIN[@]}"} --tomo_angpix "$TOMO_ANGPIX" --template_path "$TMPROC/tm_templates/$NAME.mrc" \
    --template_angpix "$TAP" --template_diameter "$DIAM" --symmetry "$SYM" --subdivisions "${SUBDIV:-3}" \
    --peak_distance "$PD" --npeaks "${NPEAKS:-2000}" --max_missing_tilts "${MAX_MISSING:-2}" --override_suffix "_$NAME" \
    --device_list $DEVICES --perdevice 1 --task_dir "$TD" ${EXTRA:-} ${EXTRA_FLAGS:-}; }
  if [[ "${DRY_RUN:-0}" == 1 ]]; then WarpTools() { printf '%q ' WarpTools "$@"; echo; }; run_tm; unset -f WarpTools; rm -rf "$TD"; continue; fi
  # watchdog: Warp restarts crashed workers forever; stop after MAX_CRASHES worker crashes (default 3)
  LOG="$TMPROC/logs/tm_${NAME}.log"; run_tm > "$LOG" 2>&1 & WPID=$!
  while kill -0 $WPID 2>/dev/null; do
    sleep 30; nc=$(grep -c 'terminate called\|CUFFT_\|CUDA error' "$LOG" 2>/dev/null || true)
    if (( ${nc:-0} >= ${MAX_CRASHES:-3} )); then
      echo "[$NAME] WATCHDOG: $nc worker crashes ($(grep -m1 -o 'CUFFT_[A-Z_]*\|CUDA error[^,]*' "$LOG")) - stopping this run"
      pkill -TERM -P $WPID 2>/dev/null; kill -TERM $WPID 2>/dev/null; sleep 5; pkill -KILL -f "task_dir $TD" 2>/dev/null; break
    fi
  done
  wait $WPID
  rc=$?; rm -rf "$TD"; dt=$(( $(date +%s) - t0 )); nser=$(wc -w <<< "${RS:-x}")
  echo "[$NAME] exit $rc after $dt s (log $TMPROC/logs/tm_${NAME}.log)"
  (( rc == 0 )) && { DONE_S=$(( DONE_S + dt )); DONE_UNITS=$(( DONE_UNITS + NS )); }
  echo -e "$NAME\t$APX\t${SUBDIV:-3}\t$SYM\t$nser\t$dt\t$rc" >> "$TMPROC/logs/tm_timings.tsv"   # for tm_cost.py --calibrate
  (( rc == 0 )) || FAILED=1
done < "$RUNS"
ls "$TMPROC"/matching/*.star 2>/dev/null | wc -l
exit $FAILED
