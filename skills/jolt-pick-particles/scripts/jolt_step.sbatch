#!/bin/bash
#SBATCH --job-name=jolt
#SBATCH --nodes=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=04:00:00
# =============================================================================
# jolt_step.sbatch - run ONE JOLT step (or the whole chain) on a JOLT project. Flags checked against JOLT main
# (a613f61) and v0.0.1_beta (4ee871c): import / detect_2d / joint_optimize / filter flags are identical in both.
# Submit through submit_jolt.sh (partition/gres/walltime from the config), or run locally (SCHEDULER=none):
#   bash jolt_step.sbatch STEP=optimize JPROJ=<jolt project>
# Parameters are KEY=VALUE arguments (or exported environment variables):
#   STEP       import | detect | optimize | filter | chain (= import if no jolt.yaml, detect, optimize, filter)
#   JPROJ      JOLT project dir (created by import; holds jolt.yaml, detect_2d/, joint_optimize/)   required
#  import:   WARP_DIR (Warp processing dir with warp_tiltseries/) required; TOMO_DIMS=X,Y,Z at the tilt-stack pixel
#            size, or TOMO_REF=<a tomogram reconstructed at that pixel size> to read X,Y,Z from its header;
#            XML_PATH, TILTSTACK_PATH (dir of <TS>/<TS>.st,.xf,.tlt; default <WARP_DIR>/warp_tiltseries/tiltstack),
#            FIDUCIALS=none|imod, PICKS_2D (pattern with {ts}: skip detect), PICKS_FRAME=raw|aligned
#  detect:   WEIGHTS (default $JOLT_WEIGHTS; 'resnet16' = Topaz's zero-shot model, much weaker), RADIUS (8),
#            TOP_K (1200) or THRESHOLD, SEED (0), KEEP_TILTS=1 keeps the preprocessed tilts (default: not kept),
#            ALLOW_ANGPIX=1 to run the 10 A/px generalist weights on stacks at another pixel size (not advised)
#  optimize: N_JOBS (default: GPUs x JOBS_PER_GPU, JOBS_PER_GPU default 1; capped at the CPU count),
#            OUTPUT_FRAME=warp|teamtomo (default warp), ITER (1), FREEZE=1 (--freeze_alignments), OUTPUT_DIR
#  filter:   OUT (default <JPROJ>/particles_<tag>.star), INPUT (default <JPROJ>/joint_optimize), MIN_FOM, MAX_RESIDUAL,
#            MIN_DET, DEDUP (px), BORDER (px), EXCLUDE_TS, KEEP_TS
#  any step: TS=<comma list> (subset), OVERWRITE=1, EXTRA="<verbatim jolt flags>", CRYOET_PROJECT=<dir with
#            cryoet_project.json> (records stages.jolt-pick-particles.steps.<step> = done|failed)
# Exit code is jolt's own: a failed step fails the job, so an afterok chain stops there.
# =============================================================================
set -o pipefail
for kv in "$@"; do
  case "$kv" in
    [A-Z]*=*) export "${kv?}" ;;
    *) echo "ERROR: argument '$kv' is not KEY=VALUE" >&2; exit 2 ;;
  esac
done
source "${CRYOET_LIB:?CRYOET_LIB not set - submit with submit_jolt.sh or export CRYOET_LIB=<skill>/scripts/_lib}/cryoet_config.sh" || exit 2
HERE="$(cd "$CRYOET_LIB/.." && pwd)"
PY="${CRYOET_PYTHON:-python3}"
: "${STEP:?STEP required (import|detect|optimize|filter|chain)}" "${JPROJ:?JPROJ required}"
cryoet_have jolt || { echo "ERROR: JOLT is not enabled (JOLT_ENABLED=$JOLT_ENABLED)" >&2; exit 3; }
cryoet_activate jolt || { echo "ERROR: could not activate JOLT (JOLT_ENV='${JOLT_ENV:-}')" >&2; exit 3; }
[ -n "${JOLT_TOPAZ_BIN:-}" ] && export JOLT_TOPAZ_BIN   # Topaz env for detect_2d (activate.sh from install_jolt.sh sets it)
echo "jolt: $(jolt --version 2>&1)  host: $(hostname)  job: ${SLURM_JOB_ID:-local $$}  step: $STEP"
[ -n "${JOLT_REPO:-}" ] && [ -d "$JOLT_REPO/.git" ] && echo "JOLT_REPO commit: $(git -C "$JOLT_REPO" rev-parse --short HEAD 2>/dev/null)"
NCPU=${SLURM_CPUS_PER_TASK:-$(nproc)}
OW=(); [ "${OVERWRITE:-0}" = 1 ] && OW=(--overwrite)
TSF=(); [ -n "${TS:-}" ] && TSF=(--ts "$TS")
# shellcheck disable=SC2206
XF=(${EXTRA:-})

record() {   # record <step> <done|failed>
  [ -n "${CRYOET_PROJECT:-}" ] && [ -f "$CRYOET_PROJECT/cryoet_project.json" ] || return 0
  "$PY" "$CRYOET_LIB/project_state.py" set "$CRYOET_PROJECT" "stages.jolt-pick-particles.steps.$1" "$2" || true
}

n_gpus() {
  if [ -n "${CUDA_VISIBLE_DEVICES:-}" ] && [ "$CUDA_VISIBLE_DEVICES" != "-1" ]; then
    echo "$CUDA_VISIBLE_DEVICES" | tr ',' '\n' | grep -c .
  elif command -v nvidia-smi >/dev/null 2>&1; then nvidia-smi -L 2>/dev/null | grep -c '^GPU '
  else echo 0; fi
}

pixel_sizes() {   # unique tilt-stack pixel sizes recorded in jolt.yaml
  python - "$JPROJ/jolt.yaml" <<'EOF'
import sys, yaml
cfg = yaml.safe_load(open(sys.argv[1]))
print(" ".join(sorted({"%g" % float(v["pixel_size"]) for v in cfg["tilt_series"].values()})))
EOF
}

do_import() {
  : "${WARP_DIR:?WARP_DIR required for import}"
  local dims="${TOMO_DIMS:-}"
  if [ -z "$dims" ] && [ -n "${TOMO_REF:-}" ]; then
    dims="$("$PY" - "$TOMO_REF" <<'EOF'
import struct, sys
with open(sys.argv[1], "rb") as f:
    nx, ny, nz = struct.unpack("<3i", f.read(12))
print("%d,%d,%d" % (nx, ny, nz))
EOF
)" || { echo "ERROR: could not read dimensions from TOMO_REF=$TOMO_REF" >&2; return 2; }
    echo "tomogram dims from $TOMO_REF: $dims (must be at the tilt-stack pixel size)"
  fi
  [ -n "$dims" ] || { echo "ERROR: give TOMO_DIMS=X,Y,Z or TOMO_REF=<tomogram at the tilt-stack pixel size>" >&2; return 2; }
  local a=(--warp_dir "$WARP_DIR" --project_dir "$JPROJ" --tomo_dims_xyz "$dims")
  [ -n "${XML_PATH:-}" ] && a+=(--xml_path "$XML_PATH")
  [ -n "${TILTSTACK_PATH:-}" ] && a+=(--tiltstack_path "$TILTSTACK_PATH")
  [ -n "${FIDUCIALS:-}" ] && a+=(--fiducials "$FIDUCIALS")
  [ -n "${WARP_SETTINGS:-}" ] && a+=(--warp_settings "$WARP_SETTINGS")   # JOLT >= bc79f4d (PR #13)
  [ -n "${PICKS_2D:-}" ] && a+=(--picks_2d "$PICKS_2D" --picks_frame "${PICKS_FRAME:-raw}")
  echo "+ jolt import ${a[*]} ${TSF[*]} ${OW[*]} ${XF[*]}"
  jolt import "${a[@]}" "${TSF[@]}" "${OW[@]}" "${XF[@]}"; local rc=$?
  [ $rc = 0 ] && echo "tilt-stack pixel size(s) in jolt.yaml: $(pixel_sizes)"
  return $rc
}

do_detect() {
  local w="${WEIGHTS:-${JOLT_WEIGHTS:-}}"
  [ -n "$w" ] || { echo "ERROR: no weights: set JOLT_WEIGHTS in the config (install_jolt.sh downloads them) or WEIGHTS=" >&2; return 2; }
  case "$w" in */*|*.sav) [ -f "$w" ] || { echo "ERROR: weights file not found: $w" >&2; return 2; } ;; esac
  local px; px="$(pixel_sizes)" || return 2
  echo "tilt-stack pixel size(s): $px A"
  if [ "$w" = "${JOLT_WEIGHTS:-}" ] || [[ "$w" == *generalist* ]]; then
    local bad; bad="$(for p in $px; do awk -v p="$p" 'BEGIN{ if (p < 9.5 || p > 10.5) print p }'; done)"
    if [ -n "$bad" ] && [ "${ALLOW_ANGPIX:-0}" != 1 ]; then
      echo "ERROR: the Topaz-Tilt generalist weights expect raw tilts at 10 A/px; these stacks are at $bad A/px." >&2
      echo "       Write the tilt stacks at 10 A/px (warptools-preprocess alignment at --angpix 10), or ALLOW_ANGPIX=1." >&2
      return 2
    fi
  fi
  cryoet_use_scratch jolt_detect
  local a=(--radius "${RADIUS:-8}" --weights "$w" --seed "${SEED:-0}" --work_dir "$SCR")
  if [ -n "${THRESHOLD:-}" ]; then a+=(--threshold "$THRESHOLD"); else a+=(--top_k "${TOP_K:-1200}"); fi
  [ "${KEEP_TILTS:-0}" = 1 ] || a+=(--no_save_tilts)
  [ "$(n_gpus)" = 0 ] && { echo "WARNING: no GPU visible: Topaz runs on the CPU (~10x slower)"; a+=(--devices cpu); }
  echo "+ jolt detect_2d $JPROJ ${a[*]} ${TSF[*]} ${OW[*]} ${XF[*]}"
  jolt detect_2d "$JPROJ" "${a[@]}" "${TSF[@]}" "${OW[@]}" "${XF[@]}"
}

do_optimize() {
  local g; g="$(n_gpus)"
  local nj="${N_JOBS:-$(( (g > 0 ? g : 1) * ${JOBS_PER_GPU:-1} ))}"
  [ "$nj" -gt "$NCPU" ] && { echo "note: N_JOBS $nj > $NCPU CPUs; using $NCPU"; nj=$NCPU; }
  local a=(--n_jobs "$nj" --output_frame "${OUTPUT_FRAME:-warp}" --iter "${ITER:-1}")
  [ "$g" = 0 ] && { echo "WARNING: no GPU visible: joint_optimize runs on the CPU (several times slower)"; a+=(--gpus cpu); }
  [ "${FREEZE:-0}" = 1 ] && a+=(--freeze_alignments)
  [ -n "${OUTPUT_DIR:-}" ] && a+=(--output_dir "$OUTPUT_DIR")
  [ -n "${WARP_SETTINGS:-}" ] && a+=(--warp_settings "$WARP_SETTINGS")   # JOLT >= bc79f4d (PR #13)
  echo "+ jolt joint_optimize $JPROJ ${a[*]} ${TSF[*]} ${OW[*]} ${XF[*]}   ($g GPU(s))"
  jolt joint_optimize "$JPROJ" "${a[@]}" "${TSF[@]}" "${OW[@]}" "${XF[@]}"; local rc=$?
  "$PY" "$HERE/jolt_status.py" "${OUTPUT_DIR:-$JPROJ/joint_optimize}" --brief || true
  return $rc
}

do_filter() {
  local in="${INPUT:-${OUTPUT_DIR:-$JPROJ/joint_optimize}}" tag="all" a=()
  [ -n "${MIN_FOM:-}" ] && { a+=(--min_fom "$MIN_FOM"); tag="fom$MIN_FOM"; }
  [ -n "${MAX_RESIDUAL:-}" ] && { a+=(--max_residual "$MAX_RESIDUAL"); tag="${tag}_res$MAX_RESIDUAL"; }
  [ -n "${MIN_DET:-}" ] && a+=(--min_detector_score "$MIN_DET")
  [ -n "${DEDUP:-}" ] && a+=(--dedup_radius "$DEDUP")
  [ -n "${BORDER:-}" ] && a+=(--border "$BORDER")
  [ -n "${EXCLUDE_TS:-}" ] && a+=(--exclude_tilt_series "$EXCLUDE_TS")
  [ -n "${KEEP_TS:-}" ] && a+=(--tilt_series "$KEEP_TS")
  local out="${OUT:-$JPROJ/particles_${tag}.star}"
  echo "+ jolt filter $in -o $out ${a[*]} ${XF[*]}"
  jolt filter "$in" -o "$out" "${a[@]}" "${XF[@]}"; local rc=$?
  [ $rc = 0 ] && [ -f "${out%.*}.json" ] && cat "${out%.*}.json"   # per-gate removal counts
  return $rc
}

run_one() {
  local s="$1" rc
  echo; echo "=== $s  $(date '+%F %T')"
  case "$s" in
    import) do_import ;; detect) do_detect ;; optimize) do_optimize ;; filter) do_filter ;;
    *) echo "ERROR: unknown STEP '$s'" >&2; return 2 ;;
  esac
  rc=$?
  if [ $rc = 0 ]; then record "$s" done; else record "$s" failed; echo "ERROR: step $s failed (rc $rc)" >&2; fi
  return $rc
}

if [ "$STEP" = chain ]; then
  steps="detect optimize filter"; [ -f "$JPROJ/jolt.yaml" ] && [ "${OVERWRITE:-0}" != 1 ] || steps="import $steps"
  [ -n "${PICKS_2D:-}" ] && steps="${steps/detect /}"
  for s in $steps; do run_one "$s" || exit $?; done
  exit 0
fi
run_one "$STEP"; exit $?
