#!/bin/bash
#SBATCH --job-name=jolt
#SBATCH --nodes=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=04:00:00
# =============================================================================
# jolt_step.sbatch - run ONE JOLT step (or the whole chain) on a JOLT project. Tested with the commits in versions.sh.
# An option the installed JOLT does not have stops the job with a message instead of being dropped.
# Submit through submit_jolt.sh (partition/gres/walltime from the config), or run locally (SCHEDULER=none):
#   bash jolt_step.sbatch STEP=optimize JPROJ=<jolt project>
# Parameters are KEY=VALUE arguments (or exported environment variables):
#   STEP       finetune | dog | import | detect | optimize | filter | chain (= import if no jolt.yaml, detect, optimize, filter;
#              with PICKER=dog: dog, import, optimize, filter)
#   JPROJ      JOLT project dir (created by import; holds jolt.yaml, detect_2d/, joint_optimize/)   required
#  finetune: train Topaz on your own labels (1 GPU; needs an imported JPROJ; read references/finetuning.md first).
#            LABELS_3D=<star> (tomogram px at the tilt-stack pixel size; LABELS_FRAME=warp|teamtomo) or LABELS_2D=<star>
#            (raw-tilt px), HELDOUT_TS=a,b (required, must have labels), EXCLUDE_TS, MODEL (required: generalist =
#            JOLT_WEIGHTS, for ribosome-like particles | resnet16 = stock Topaz | a .sav file), EPOCHS, EPOCH_SIZE, MAX_ABS_ANGLE,
#            NUM_PARTICLES_FACTOR (1.5) or NUM_PARTICLES, LABEL_RADIUS (3 px, the label disc), SEED (0; does not make training repeatable), BUILD_ONLY=1 (build and check the training data, no training)
#  dog:      2D picks with the DoG picker instead of Topaz (CPU; DOGPICK_BIN from install_dogpick.sh), written to
#            <JPROJ>/dog_picks/<TS>/<TS>_picks.star. DOG_MODE=tilt (DIAMETER=<A>) | pyramid (BLOB="D or DMIN:DMAX ..."
#            and/or RING="DIN/DOUT ...", A, space separated), DOG_TOP_K (1200, shared by all shapes), APIX (default: MRC
#            header), DOG_EXTRA="<verbatim dogpick flags>"; stacks from WARP_DIR or TILTSTACK_PATH, TS=<subset>
#  import:   WARP_DIR (Warp processing dir with warp_tiltseries/) required; TOMO_DIMS=X,Y,Z at the tilt-stack pixel
#            size, or TOMO_REF=<a tomogram reconstructed at that pixel size> to read X,Y,Z from its header;
#            XML_PATH (Warp XMLs; JOLT >= ac44279 also takes the ALIGNMENT from them) or XF_PATH (pattern with {ts};
#            alignment from .xf files), TILTSTACK_PATH (dir of <TS>/<TS>.st,.xf,.tlt; default <WARP_DIR>/warp_tiltseries/tiltstack),
#            FIDUCIALS=none|imod, PICKS_2D (pattern with {ts}: skip detect), PICKS_FRAME=raw|aligned
#  detect:   WEIGHTS (default $JOLT_WEIGHTS; 'resnet16' = Topaz's zero-shot model, much weaker), RADIUS (8),
#            TOP_K (1200) or THRESHOLD, SEED (0), KEEP_TILTS=1 keeps the preprocessed tilts (default: not kept),
#            ALLOW_ANGPIX=1 to run the 10 A/px generalist weights on stacks at another pixel size (not advised)
#  optimize: N_JOBS (default: GPUs x JOBS_PER_GPU, JOBS_PER_GPU default 1; capped at the CPU count),
#            OUTPUT_FRAME=warp|teamtomo (default warp), ITER (1), FREEZE=1 (--freeze_alignments), OUTPUT_DIR,
#            WRITE_XML=1 (refined alignment in copies of the Warp XMLs, then jolt_to_warp.sbatch), INIT_BA=mlesac|sinkhorn
#            (default mlesac), SEARCH_RADIUS (tilt-stack px, default 12; not below 8)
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
[ "$STEP" = dog ] || cryoet_have jolt || { echo "ERROR: JOLT is not enabled (JOLT_ENABLED=$JOLT_ENABLED)" >&2; exit 3; }
[ "$STEP" = dog ] || cryoet_activate jolt || { echo "ERROR: could not activate JOLT (JOLT_ENV='${JOLT_ENV:-}')" >&2; exit 3; }
[ -n "${JOLT_TOPAZ_BIN:-}" ] && export JOLT_TOPAZ_BIN   # Topaz env for detect_2d (activate.sh from install_jolt.sh sets it)
echo "jolt: $(jolt --version 2>&1 | tail -1)  dogpick: ${DOGPICK_BIN:-none}  host: $(hostname)  job: ${SLURM_JOB_ID:-local $$}  step: $STEP"
[ -n "${JOLT_HOME:-}" ] && [ -f "$JOLT_HOME/VERSION" ] && grep '^commit=' "$JOLT_HOME/VERSION"
[ -z "${JOLT_HOME:-}" ] && [ -n "${JOLT_REPO:-}" ] && [ -d "$JOLT_REPO/.git" ] && echo "JOLT_REPO commit: $(git -C "$JOLT_REPO" rev-parse --short HEAD 2>/dev/null)"
NCPU=${SLURM_CPUS_PER_TASK:-$(nproc)}
OW=(); [ "${OVERWRITE:-0}" = 1 ] && OW=(--overwrite)
TSF=(); [ -n "${TS:-}" ] && TSF=(--ts "$TS")
# shellcheck disable=SC2206
XF=(${EXTRA:-})

record() {   # record <step> <done|failed>
  [ -n "${CRYOET_PROJECT:-}" ] && [ -f "$CRYOET_PROJECT/cryoet_project.json" ] || return 0
  "$PY" "$CRYOET_LIB/project_state.py" set "$CRYOET_PROJECT" "stages.jolt-pick-particles.steps.$1" "$2" || true
}

need() {   # need <jolt command> <flag>: stop if the installed JOLT lacks an option the user asked for
  jolt "$1" --help 2>&1 | grep -q -- "$2" && return 0
  echo "ERROR: this JOLT has no '$1 $2'. Install the tested version in a new folder (install_jolt.sh --prefix <new dir>)." >&2
  return 1
}

do_dog() {
  [ -n "${DOGPICK_BIN:-}" ] && [ -x "$DOGPICK_BIN" ] || { echo "ERROR: DOGPICK_BIN is not set or not executable (install_dogpick.sh)" >&2; return 3; }
  local root="${TILTSTACK_PATH:-${WARP_DIR:+$WARP_DIR/warp_tiltseries/tiltstack}}" mode="${DOG_MODE:-tilt}" a=() st=() x t
  [ -d "$root" ] || { echo "ERROR: no tilt-stack folder '$root' (WARP_DIR= or TILTSTACK_PATH=)" >&2; return 2; }
  case "$mode" in
    tilt) [ -n "${DIAMETER:-}" ] || { echo "ERROR: DOG_MODE=tilt needs DIAMETER=<particle diameter, A>" >&2; return 2; }
          a=(--diameter "$DIAMETER") ;;
    pyramid) [ -n "${BLOB:-}${RING:-}" ] || { echo "ERROR: DOG_MODE=pyramid needs BLOB= and/or RING= (A)" >&2; return 2; }
             for x in ${BLOB:-}; do a+=(--blob "$x"); done; for x in ${RING:-}; do a+=(--ring "$x"); done ;;
    *) echo "ERROR: DOG_MODE must be tilt or pyramid" >&2; return 2 ;;
  esac
  [ -n "${APIX:-}" ] && a+=(--apix "$APIX")
  for t in $(if [ -n "${TS:-}" ]; then echo "${TS//,/ }"; else ls "$root"; fi); do
    if [ -f "$root/$t/$t.st" ]; then st+=("$root/$t/$t.st")
    elif [ -n "${TS:-}" ]; then echo "ERROR: no $root/$t/$t.st" >&2; return 2; fi
  done
  [ ${#st[@]} -gt 0 ] || { echo "ERROR: no <TS>/<TS>.st under $root" >&2; return 2; }
  # shellcheck disable=SC2206
  a+=(--top_k "${DOG_TOP_K:-1200}" ${DOG_EXTRA:-})
  echo "+ $DOGPICK_BIN $mode <${#st[@]} stacks> ${a[*]} --out $JPROJ/dog_picks"
  "$DOGPICK_BIN" "$mode" "${st[@]}" "${a[@]}" --out "$JPROJ/dog_picks"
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
  [ -n "${XML_PATH:-}" ] && [ -n "${XF_PATH:-}" ] && { echo "ERROR: give XML_PATH or XF_PATH, not both" >&2; return 2; }
  [ -n "${XML_PATH:-}" ] && a+=(--xml_path "$XML_PATH")
  [ -n "${XF_PATH:-}" ] && { need import --xf_path || return 2; a+=(--xf_path "$XF_PATH"); }
  [ -n "${TILTSTACK_PATH:-}" ] && a+=(--tiltstack_path "$TILTSTACK_PATH")
  [ -n "${FIDUCIALS:-}" ] && a+=(--fiducials "$FIDUCIALS")
  [ -n "${WARP_SETTINGS:-}" ] && a+=(--warp_settings "$WARP_SETTINGS")   # JOLT >= bc79f4d (PR #13)
  [ -n "${PICKS_2D:-}" ] && a+=(--picks_2d "$PICKS_2D" --picks_frame "${PICKS_FRAME:-raw}")
  echo "+ jolt import ${a[*]} ${TSF[*]} ${OW[*]} ${XF[*]}"
  jolt import "${a[@]}" "${TSF[@]}" "${OW[@]}" "${XF[@]}"; local rc=$?
  [ $rc = 0 ] && echo "tilt-stack pixel size(s) in jolt.yaml: $(pixel_sizes)"
  return $rc
}

finetuned_weights() {   # weights recorded in jolt.yaml by jolt finetune
  python - "$JPROJ/jolt.yaml" <<'EOF'
import sys, yaml
cfg = yaml.safe_load(open(sys.argv[1]))
print((((cfg.get("commands") or {}).get("finetune") or {}).get("outputs") or {}).get("weights") or "")
EOF
}

topaz_disc_ratio() {   # topaz_disc_ratio <radius>: how many times too large Topaz counts a 2D label disc (1 = correct)
  # Topaz 0.3.18 counts 2D discs as 3D blocks, (2r+1)x too many pixels. JOLT passes the correct class prior, but Topaz then
  # compares it with its own inflated label fraction and refuses to train. Measured, not assumed: some installs are fixed.
  local py; py="$(dirname "${JOLT_TOPAZ_BIN:-$(command -v topaz)}")/python"
  [ -x "$py" ] || { echo "ERROR: no python next to Topaz ($py); set JOLT_TOPAZ_BIN" >&2; return 1; }
  "$py" - "$1" <<'EOF'
import sys
from topaz.stats import pixels_given_radius
r = int(sys.argv[1])
true = sum(x * x + y * y <= r * r for x in range(-r, r + 1) for y in range(-r, r + 1))
print("%g" % (pixels_given_radius(r, 2) / true))
EOF
}

jolt_fixes_disc() {   # true if this JOLT corrects Topaz's label count itself (then nothing may be corrected here)
  python -c 'import sys; from jolt import _topaz_train as t; sys.exit(not hasattr(t, "fix_label_disc_count"))' 2>/dev/null
}

check_prior() {   # check_prior <factor>: did Topaz train on (factor - 1) x the true label fraction?
  python - "$JPROJ/finetune/train/topaz_train.log" "$JPROJ/finetune/finetune.log" "$1" "${NUM_PARTICLES:-}" <<'EOF'
import re, sys
topaz, log = open(sys.argv[1]).read(), open(sys.argv[2]).read()
obs = re.findall(r"^#?\s*\d+\ttrain\t([\d.eE+-]+)", topaz, re.M)
pi = re.findall(r"^# pi = ([\d.eE+-]+)", topaz, re.M)
lab = re.findall(r"class prior: ([\d.]+) labels per training.*?label fraction ~([\d.]+)", log)
if not (obs and pi and lab):
    sys.exit("WARNING: could not read the class prior from the logs; check it by hand (references/finetuning.md)")
per_image, frac = map(float, lab[-1])
factor = float(sys.argv[4]) / per_image if sys.argv[4] else float(sys.argv[3])
got, want = float(pi[-1]) - float(obs[-1]), (factor - 1) * frac
print("class prior check: Topaz trained on %.5f, intended %.5f" % (got, want))
if abs(got - want) > 0.05 * want + 1e-5:
    sys.exit("ERROR: these differ, so the model was trained with the wrong particle density. Do not use these weights.")
EOF
}

do_finetune() {
  if { [ -n "${LABELS_3D:-}" ] && [ -n "${LABELS_2D:-}" ]; } || [ -z "${LABELS_3D:-}${LABELS_2D:-}" ]; then
    echo "ERROR: give exactly one of LABELS_3D= or LABELS_2D=" >&2; return 2; fi
  [ -n "${HELDOUT_TS:-}" ] || { echo "ERROR: HELDOUT_TS= required: labeled tilt series kept out of training" >&2; return 2; }
  need finetune --select || return 2   # older JOLT: shorter training and a class prior that was too large
  local m="${MODEL:-}" a=()
  [ "$m" = generalist ] && m="${JOLT_WEIGHTS:-}"
  [ -n "$m" ] || { echo "ERROR: MODEL= required: generalist (needs JOLT_WEIGHTS; ribosome-like particles), resnet16 (stock Topaz) or a .sav file" >&2; return 2; }
  case "$m" in */*|*.sav) [ -f "$m" ] || { echo "ERROR: starting model not found: $m" >&2; return 2; } ;; esac
  if [ -n "${LABELS_3D:-}" ]; then a+=(--labels_3d "$LABELS_3D" --labels_frame "${LABELS_FRAME:-warp}"); else a+=(--labels_2d "$LABELS_2D"); fi
  a+=(--heldout_ts "$HELDOUT_TS" --model "$m" --seed "${SEED:-0}")
  [ -n "${EXCLUDE_TS:-}" ] && a+=(--exclude_ts "$EXCLUDE_TS")
  [ -n "${WARP_SETTINGS:-}" ] && a+=(--warp_settings "$WARP_SETTINGS")
  [ -n "${EPOCHS:-}" ] && a+=(--epochs "$EPOCHS")
  [ -n "${EPOCH_SIZE:-}" ] && a+=(--epoch_size "$EPOCH_SIZE")
  [ -n "${MAX_ABS_ANGLE:-}" ] && a+=(--max_abs_angle "$MAX_ABS_ANGLE")
  local ratio r="${LABEL_RADIUS:-3}" fac="${NUM_PARTICLES_FACTOR:-1.5}"
  case "${EXTRA:-}" in *--radius*|*--num_particles*) echo "ERROR: use LABEL_RADIUS, NUM_PARTICLES or NUM_PARTICLES_FACTOR, not EXTRA" >&2; return 2 ;; esac
  [ -n "${LABEL_RADIUS:-}" ] && a+=(--radius "$r")
  if jolt_fixes_disc; then ratio=1; echo "note: this JOLT corrects Topaz's label count itself"
  else ratio="$(topaz_disc_ratio "$r")" || return 2; fi
  if [ "$ratio" = 1 ]; then
    if [ -n "${NUM_PARTICLES:-}" ]; then a+=(--num_particles "$NUM_PARTICLES")
    elif [ -n "${NUM_PARTICLES_FACTOR:-}" ]; then a+=(--num_particles_factor "$fac"); fi
  elif [ -n "${NUM_PARTICLES:-}" ]; then
    echo "ERROR: this Topaz miscounts label pixels (${ratio}x); NUM_PARTICLES cannot be corrected for that. Use" >&2
    echo "       NUM_PARTICLES_FACTOR=<true particles / labeled particles> instead (default 1.5)." >&2; return 2
  else
    # Topaz trains on (prior - its own label fraction): raising the factor by ratio-1 gives exactly the intended value
    fac="$(awk -v f="$fac" -v q="$ratio" 'BEGIN{printf "%g", f + q - 1}')"
    echo "note: this Topaz counts label pixels ${ratio}x too high; passing factor $fac = ${NUM_PARTICLES_FACTOR:-1.5} + $ratio - 1 to cancel it."
    echo "      The 'num_particles' and 'pi' printed below include this correction."
    a+=(--num_particles_factor "$fac")
  fi
  if [ "${BUILD_ONLY:-0}" = 1 ]; then a+=(--dry_run)
  elif [ "$(n_gpus)" = 0 ]; then echo "ERROR: no GPU visible: training on the CPU is impractical (BUILD_ONLY=1 works without one)" >&2; return 2; fi
  echo "tilt-stack pixel size(s): $(pixel_sizes) A"
  echo "+ jolt finetune $JPROJ ${a[*]} ${OW[*]} ${XF[*]}"
  jolt finetune "$JPROJ" "${a[@]}" "${OW[@]}" "${XF[@]}" || return 1
  [ "${BUILD_ONLY:-0}" = 1 ] && return 0
  check_prior "${NUM_PARTICLES_FACTOR:-1.5}" || return 1
  echo "fine-tuned weights: $(finetuned_weights)"
  echo "Next: score them against the starting model on the held-out series before using them (references/finetuning.md)."
}

do_detect() {
  local w="${WEIGHTS:-${JOLT_WEIGHTS:-}}" ft; ft="$(finetuned_weights)"
  if [ "${WEIGHTS:-}" = finetuned ]; then
    [ -n "$ft" ] || { echo "ERROR: WEIGHTS=finetuned, but this project has no fine-tuned weights" >&2; return 2; }
    w="$ft"
  elif [ -n "$ft" ] && [ -z "${WEIGHTS:-}" ]; then
    echo "ERROR: this project has fine-tuned weights. Say which to use: WEIGHTS=finetuned or WEIGHTS=$w" >&2; return 2
  fi
  echo "2D weights: $w"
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
  [ "${WRITE_XML:-0}" = 1 ] && { need joint_optimize --write_xml || return 2; a+=(--write_xml); }
  [ -n "${INIT_BA:-}" ] && { need joint_optimize --init_ba || return 2; a+=(--init_ba "$INIT_BA"); }
  [ -n "${SEARCH_RADIUS:-}" ] && { need joint_optimize ' --search_radius' || return 2; a+=(--search_radius "$SEARCH_RADIUS")
    [ "${SEARCH_RADIUS%%.*}" -ge 8 ] || echo "WARNING: SEARCH_RADIUS=$SEARCH_RADIUS is below 8 px: expect few or zero particles" >&2; }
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
  [ $rc = 0 ] && [ -f "${out%.*}.json" ] && { cat "${out%.*}.json"; echo; }   # per-gate removal counts
  return $rc
}

run_one() {
  local s="$1" rc
  echo; echo "=== $s  $(date '+%F %T')"
  case "$s" in
    finetune) do_finetune ;; dog) do_dog ;; import) do_import ;; detect) do_detect ;; optimize) do_optimize ;; filter) do_filter ;;
    *) echo "ERROR: unknown STEP '$s'" >&2; return 2 ;;
  esac
  rc=$?
  if [ $rc = 0 ]; then record "$s" done; else record "$s" failed; echo "ERROR: step $s failed (rc $rc)" >&2; fi
  return $rc
}

# with the DoG picker the picks exist before the import, which registers them
[ "${PICKER:-topaz}" = dog ] && PICKS_2D="${PICKS_2D:-$JPROJ/dog_picks/{ts\}/{ts\}_picks.star}"
if [ "$STEP" = chain ]; then
  steps="detect optimize filter"; [ -f "$JPROJ/jolt.yaml" ] && [ "${OVERWRITE:-0}" != 1 ] || steps="import $steps"
  [ -n "${PICKS_2D:-}" ] && steps="${steps/detect /}"
  [ "${PICKER:-topaz}" = dog ] && steps="dog $steps"
  for s in $steps; do run_one "$s" || exit $?; done
  exit 0
fi
run_one "$STEP"; exit $?
