#!/usr/bin/env bash
#SBATCH --job-name=recon_for_tm
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
# =============================================================================
# recon_for_tm.sbatch - BRIGHT-density reconstructions for template matching, in the private TM processing folder.
# ts_template_match reads <TMPROC>/reconstruction/<ts>_<A>Apx.mrc as it is; it needs protein bright (no --dont_invert).
# Env: SETTINGS (tilt-series .settings), TMPROC (from prepare_tm_folder.sh), ANGPIX (= --tomo_angpix of the TM run; several "10 5" -> one
#      reconstruction per pixel size, all into TMPROC - or run one job per TM folder),
#      optional SERIES ("ts1 ts2", needs TOMOSTAR_DIR), DEVICES (default: all visible GPUs), EXTRA_FLAGS.
# Submit: source "${CLAUDE_SKILL_DIR}/scripts/_lib/cryoet_config.sh"
#   CRYOET_SBATCH_OPTS="-o <log>/recon_%j.out" SETTINGS=.. TMPROC=.. ANGPIX=10 cryoet_submit gpu 1 01:00:00 recon_for_tm.sbatch
# Then: check_contrast.py on the result must say BRIGHT.
# =============================================================================
set -eo pipefail
[[ "${1:-}" == -h || "${1:-}" == --help ]] && { sed -n '/^# ====/,/^# ====/p' "$0"; exit 0; }
CRYOET_LIB="${CRYOET_LIB:-$(cd "$(dirname "$0")" && pwd)/_lib}"; source "$CRYOET_LIB/cryoet_config.sh" || exit 2
: "${SETTINGS:?}" "${TMPROC:?}" "${ANGPIX:?}"
ls "$TMPROC"/*.xml >/dev/null 2>&1 || { echo "ERROR: no XMLs in $TMPROC (run prepare_tm_folder.sh)" >&2; exit 1; }
cryoet_activate warp || exit 2
IN=(); if [[ -n "${SERIES:-}" ]]; then : "${TOMOSTAR_DIR:?SERIES needs TOMOSTAR_DIR}"; for s in $SERIES; do IN+=("$TOMOSTAR_DIR/$s.tomostar"); done; fi
NG=$( { nvidia-smi -L 2>/dev/null || true; } | grep -c '^GPU' || true); DEVICES=${DEVICES:-$(seq -s' ' 0 $(( ${NG:-1} > 0 ? NG - 1 : 0 )))}
TD=$(cryoet_scratch tmrecon 2>/dev/null || echo "$TMPROC/tasks_recon_${SLURM_JOB_ID:-$$}"); mkdir -p "$TD"; trap 'rm -rf "$TD"' EXIT
echo "=== recon_for_tm ${SLURM_JOB_ID:-local} on $(hostname) $(date) | $TMPROC | ${ANGPIX} A/px | series: ${SERIES:-all}"
# shellcheck disable=SC2086
RC=0
for AP in ${ANGPIX//,/ }; do
  WarpTools ts_reconstruct --settings "$SETTINGS" --input_processing "$TMPROC" --output_processing "$TMPROC" \
    --angpix "$AP" ${IN:+--input_data "${IN[@]}"} --device_list $DEVICES --perdevice 1 --task_dir "$TD" ${EXTRA_FLAGS:-} || RC=$?
done
(( RC == 0 )) || { echo "ts_reconstruct failed rc=$RC"; exit $RC; }
ls "$TMPROC"/reconstruction/*Apx.mrc | wc -l
