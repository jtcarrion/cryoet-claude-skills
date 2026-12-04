#!/usr/bin/env bash
# =============================================================================
# tm_run.sbatch - WarpTools ts_template_match for a list of runs (target, mirror, nulls, positive control).
# Env: SETTINGS (.settings), TMPROC (private TM processing folder with BRIGHT reconstructions at TOMO_ANGPIX),
#      TOMO_ANGPIX, RUNS (file: one run per line  name|template.mrc|template_angpix|diameter_A|symmetry[|extra flags]),
#      optional SERIES ("ts1 ts2", needs TOMOSTAR_DIR), SUBDIV (3 = 7.5 deg), NPEAKS (2000), PEAK_DIST (A; default
#      0.75 x diameter), MAX_MISSING (2), DEVICES (default all visible), EXTRA_FLAGS (all runs).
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
: "${SETTINGS:?}" "${TMPROC:?}" "${TOMO_ANGPIX:?}" "${RUNS:?}"
APX=$(printf '%.2f' "$TOMO_ANGPIX"); ls "$TMPROC"/reconstruction/*_"${APX}"Apx.mrc >/dev/null 2>&1 \
  || { echo "ERROR: no reconstructions at ${APX} A/px in $TMPROC/reconstruction (recon_for_tm.sbatch)" >&2; exit 1; }
cryoet_activate warp || exit 2
IN=(); if [[ -n "${SERIES:-}" ]]; then : "${TOMOSTAR_DIR:?SERIES needs TOMOSTAR_DIR}"; for s in $SERIES; do IN+=("$TOMOSTAR_DIR/$s.tomostar"); done; fi
NG=$( { nvidia-smi -L 2>/dev/null || true; } | grep -c '^GPU' || true); DEVICES=${DEVICES:-$(seq -s' ' 0 $(( ${NG:-1} > 0 ? NG - 1 : 0 )))}
mkdir -p "$TMPROC/tm_templates" "$TMPROC/logs"; FAILED=0
echo "=== tm_run ${SLURM_JOB_ID:-local} on $(hostname) $(date) | $TMPROC | ${APX} A/px | devices $DEVICES | series ${SERIES:-all}"
while IFS='|' read -r NAME TPL TAP DIAM SYM EXTRA; do
  [[ -z "${NAME// }" || "$NAME" == \#* ]] && continue
  [[ -s "$TPL" ]] || { echo "[$NAME] ERROR template not found: $TPL"; FAILED=1; continue; }
  if [[ -z "${FORCE:-}" && -z "${SERIES:-}" ]] && ls "$TMPROC"/matching/*_"${APX}"Apx_"$NAME".star >/dev/null 2>&1; then echo "[$NAME] done before - skip (FORCE=1 to redo)"; continue; fi
  ln -sfn "$(readlink -f "$TPL")" "$TMPROC/tm_templates/$NAME.mrc"
  PD=${PEAK_DIST:-$(awk -v d="$DIAM" 'BEGIN{printf "%.0f", 0.75*d}')}
  TD=$(cryoet_scratch "tm_$NAME" 2>/dev/null || echo "$TMPROC/tasks_${NAME}_${SLURM_JOB_ID:-$$}"); mkdir -p "$TD"
  t0=$(date +%s); echo "[$NAME] $(basename "$TPL") @ ${TAP} A, diameter $DIAM, $SYM, peak distance $PD ${EXTRA:-}"
  # shellcheck disable=SC2086
  WarpTools ts_template_match --settings "$SETTINGS" --input_processing "$TMPROC" --output_processing "$TMPROC" \
    ${IN:+--input_data "${IN[@]}"} --tomo_angpix "$TOMO_ANGPIX" --template_path "$TMPROC/tm_templates/$NAME.mrc" \
    --template_angpix "$TAP" --template_diameter "$DIAM" --symmetry "$SYM" --subdivisions "${SUBDIV:-3}" \
    --peak_distance "$PD" --npeaks "${NPEAKS:-2000}" --max_missing_tilts "${MAX_MISSING:-2}" --override_suffix "_$NAME" \
    --device_list $DEVICES --perdevice 1 --task_dir "$TD" ${EXTRA:-} ${EXTRA_FLAGS:-} > "$TMPROC/logs/tm_${NAME}.log" 2>&1
  rc=$?; rm -rf "$TD"; echo "[$NAME] exit $rc after $(( $(date +%s) - t0 )) s (log $TMPROC/logs/tm_${NAME}.log)"
  (( rc == 0 )) || FAILED=1
done < "$RUNS"
ls "$TMPROC"/matching/*.star 2>/dev/null | wc -l
exit $FAILED
