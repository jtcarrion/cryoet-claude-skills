#!/bin/bash
# submit_jolt.sh - queue JOLT steps (jolt_step.sbatch) the site's way: partition/gres/account from the config.
#
#   submit_jolt.sh STEP [--gpus N] [--time T] [--mem M] [--cpus C] [--after JOBID] [--log-dir DIR]
#                       [--project CRYOET_PROJECT] [--dry-run] KEY=VALUE ...
#
# STEP     finetune (1 GPU, or CPU with BUILD_ONLY=1; never part of 'all') | dog (CPU, DoG 2D picks) | import (CPU) | detect (GPU, jolt detect_2d) | optimize (GPU, jolt joint_optimize) | filter (CPU)
#          PICKER=dog: all = dog -> import -> optimize -> filter (2D picks from the DoG picker instead of Topaz)
#          | all = import (only if WARP_DIR= is given) -> detect -> optimize -> filter, chained with afterok
#            (SCHEDULER=none: one local job that runs the same steps in order and stops at the first failure)
# KEY=VALUE go to jolt_step.sbatch (see its header): JPROJ= is always required; import needs WARP_DIR= and
#          TOMO_DIMS= or TOMO_REF=; detect takes WEIGHTS/RADIUS/TOP_K/SEED; optimize N_JOBS or JOBS_PER_GPU, OUTPUT_FRAME;
#          filter MIN_FOM/DEDUP/BORDER/OUT. Unknown keys are passed through untouched.
# --gpus   detect/optimize, default 1 (jolt uses every visible GPU). Capped by SLURM_MAX_GPUS_PER_JOB.
# --time   defaults: finetune 06:00:00, import 00:30:00, detect 04:00:00, optimize 08:00:00, filter 00:30:00; capped at SLURM_MAX_WALLTIME.
# --cpus   default 8; optimize: max(8, N_JOBS + 2) (each tilt series process uses one CPU math thread).
# --after  start only after JOBID succeeded (afterok; Slurm only).
# --log-dir default <JPROJ>/logs (created). Slurm logs: jolt_<step>_<jobid>.out; local: jolt_step.sbatch.<pid>.log.
# --project  a dir with cryoet_project.json: records stages.jolt-pick-particles.{status,jolt_project,jobs.<step>}.
# --dry-run  print the submission commands only (show them to the user first).
# Prints one line per job: "<step> <jobid>" (slurm) or "<step> local:<pid>". Never waits on or polls the queue.
set -o pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
usage() { sed -n '2,21p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }
case "${1:-}" in
  finetune|dog|import|detect|optimize|filter|all) STEP="$1"; shift ;;
  -h|--help|"") usage; exit 0 ;;
  *) echo "first argument must be finetune, dog, import, detect, optimize, filter or all" >&2; usage >&2; exit 2 ;;
esac
gpus=1; t=""; mem=""; cpus=""; after=""; logdir=""; proj=""; dry=0; kv=()
while [ $# -gt 0 ]; do
  case "$1" in
    --gpus) gpus="$2"; shift 2 ;;
    --time) t="$2"; shift 2 ;;
    --mem) mem="$2"; shift 2 ;;
    --cpus) cpus="$2"; shift 2 ;;
    --after) after="$2"; shift 2 ;;
    --log-dir) logdir="$2"; shift 2 ;;
    --project) proj="$2"; shift 2 ;;
    --dry-run) dry=1; shift ;;
    -h|--help) usage; exit 0 ;;
    [A-Z]*=*) kv+=("$1"); shift ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
getkv() { local k="$1" v=""; for x in "${kv[@]}"; do case "$x" in "$k="*) v="${x#*=}" ;; esac; done; echo "$v"; }
JPROJ="$(getkv JPROJ)"
[ -n "$JPROJ" ] || { echo "ERROR: JPROJ=<jolt project dir> is required" >&2; exit 2; }
# jobs start in the log dir: make every path-valued key absolute
for i in "${!kv[@]}"; do
  k="${kv[$i]%%=*}"; v="${kv[$i]#*=}"
  case "$k" in
    JPROJ|WARP_DIR|WARP_SETTINGS|TOMO_REF|XML_PATH|XF_PATH|TILTSTACK_PATH|PICKS_2D|OUT|INPUT|OUTPUT_DIR|WEIGHTS|LABELS_3D|LABELS_2D|MODEL|CRYOET_PROJECT)
      case "$v" in /*|"") ;; *) [[ "$k" = WEIGHTS || "$k" = MODEL ]] && [[ "$v" != */* && "$v" != *.sav ]] || kv[$i]="$k=$(pwd)/$v" ;; esac ;;
  esac
done
JPROJ="$(getkv JPROJ)"

source "$HERE/_lib/cryoet_config.sh" || exit 2
if [ "$STEP" = dog ] || [ "$(getkv PICKER)" = dog ]; then
  [ -x "${DOGPICK_BIN:-}" ] || { echo "The DoG picker is not installed (DOGPICK_BIN). Install it with $HERE/install_dogpick.sh (as a CPU job)." >&2; exit 3; }
fi
if [ "$STEP" != dog ] && ! cryoet_have jolt; then
  echo "JOLT is not enabled (JOLT_ENABLED=${JOLT_ENABLED:-no})." >&2
  echo "Install it with $HERE/install_jolt.sh (as a CPU job), then set JOLT_ENABLED/JOLT_ENV/JOLT_WEIGHTS/JOLT_REPO in $CRYOET_SKILLS_CONFIG." >&2
  exit 3
fi
[ -n "${JOLT_ENV:-}" ] || echo "note: JOLT_ENV is empty: jobs rely on jolt already being on PATH" >&2
export CRYOET_LIB="$HERE/_lib"
case "$proj" in /*|"") ;; *) proj="$(pwd)/$proj" ;; esac
[ -n "$proj" ] && [ ! -f "$proj/cryoet_project.json" ] && { echo "ERROR: no $proj/cryoet_project.json" >&2; exit 2; }
logdir="${logdir:-$JPROJ/logs}"
case "$logdir" in /*) ;; *) logdir="$(pwd)/$logdir" ;; esac
[ "$dry" = 1 ] || mkdir -p "$logdir" || exit 1

secs() {
  local v="$1" d=0 h=0 m=0 s=0
  case "$v" in *-*) d="${v%%-*}"; v="${v#*-}" ;; esac
  IFS=: read -r a b c <<< "$v"
  if [ -n "$c" ]; then h=$a; m=$b; s=$c; elif [ -n "$b" ]; then h=$a; m=$b; else m=$a; fi
  echo $(( 10#${d:-0} * 86400 + 10#${h:-0} * 3600 + 10#${m:-0} * 60 + 10#${s:-0} ))
}
if [ -n "${SLURM_MAX_GPUS_PER_JOB:-}" ] && [ "$gpus" -gt "$SLURM_MAX_GPUS_PER_JOB" ]; then
  echo "ERROR: --gpus $gpus > SLURM_MAX_GPUS_PER_JOB=$SLURM_MAX_GPUS_PER_JOB" >&2; exit 2
fi
if [ -n "$after" ] && [ "$SCHEDULER" != slurm ]; then
  echo "ERROR: --after needs SCHEDULER=slurm; with SCHEDULER=none use STEP all (one local chain job)" >&2; exit 2
fi

record() {  # record KEY VALUE
  [ -n "$proj" ] || return 0
  "${CRYOET_PYTHON:-python3}" "$HERE/_lib/project_state.py" set "$proj" "stages.jolt-pick-particles.$1" "$2" \
    || echo "WARNING: could not record $1 in $proj" >&2
}

# submit_one STEP_FOR_JOB KIND NGPU DEP -> prints the job id on stdout
submit_one() {
  local s="$1" kind="$2" ng="$3" dep="$4" tt="$t" c="$cpus" opts="--export=ALL"
  case "$s" in dog|import|filter) tt="${tt:-00:30:00}" ;; detect) tt="${tt:-04:00:00}" ;; finetune) tt="${tt:-06:00:00}" ;; *) tt="${tt:-08:00:00}" ;; esac
  if [ -n "${SLURM_MAX_WALLTIME:-}" ] && [ "$(secs "$tt")" -gt "$(secs "$SLURM_MAX_WALLTIME")" ]; then
    echo "note: --time $tt exceeds SLURM_MAX_WALLTIME; capped to $SLURM_MAX_WALLTIME" >&2; tt="$SLURM_MAX_WALLTIME"
  fi
  if [ -z "$c" ]; then
    c=8
    if [ "$s" = optimize ] || [ "$s" = chain ]; then
      local nj; nj="$(getkv N_JOBS)"; [ -n "$nj" ] || nj=$(( ng * $( v=$(getkv JOBS_PER_GPU); echo "${v:-1}") ))
      [ $(( nj + 2 )) -gt "$c" ] && c=$(( nj + 2 ))
    fi
  fi
  opts="$opts --cpus-per-task=$c --job-name=jolt_$s"
  [ -n "$mem" ] && opts="$opts --mem=$mem"
  opts="$opts --output=$logdir/jolt_${s}_%j.out"
  [ -n "$dep" ] && opts="$opts --dependency=afterok:$dep"
  local saved="${CRYOET_SBATCH_OPTS:-}"
  if [ "$dry" = 1 ]; then
    if [ "$SCHEDULER" = slurm ]; then
      echo "sbatch --parsable $(cryoet_sbatch_args "$kind" "$ng" "$tt") $saved $opts $HERE/jolt_step.sbatch STEP=$s ${kv[*]}${proj:+ CRYOET_PROJECT=$proj}" >&2
    else
      echo "(cd $logdir && bash $HERE/jolt_step.sbatch STEP=$s ${kv[*]}${proj:+ CRYOET_PROJECT=$proj} &)   # SCHEDULER=none" >&2
    fi
    echo "DRYRUN_$s"; return 0
  fi
  local out rc
  out="$(cd "$logdir" && CRYOET_SBATCH_OPTS="$saved $opts" cryoet_submit "$kind" "$ng" "$tt" "$HERE/jolt_step.sbatch" \
         STEP="$s" "${kv[@]}" ${proj:+CRYOET_PROJECT="$proj"})"; rc=$?
  [ $rc = 0 ] && [ -n "$out" ] || { echo "ERROR: submission of $s failed (rc $rc): $out" >&2; return 1; }
  out="${out%% *}"; echo "${out%%;*}"
}

steps="$STEP"
if [ "$STEP" = all ]; then
  if [ "$SCHEDULER" != slurm ]; then steps="chain"
  else
    steps="detect optimize filter"
    if [ -n "$(getkv WARP_DIR)" ]; then steps="import $steps"
    elif [ "$dry" != 1 ] && [ ! -f "$JPROJ/jolt.yaml" ]; then
      echo "ERROR: $JPROJ/jolt.yaml does not exist: give WARP_DIR= (and TOMO_DIMS= or TOMO_REF=) to import first" >&2; exit 2
    fi
    [ -n "$(getkv PICKS_2D)" ] && steps="${steps/detect /}"
    if [ "$(getkv PICKER)" = dog ]; then
      case "$steps" in import*) ;; *) echo "ERROR: PICKER=dog needs WARP_DIR= (the picks are registered by import)" >&2; exit 2 ;; esac
      steps="dog ${steps/detect /}"
    fi
  fi
fi
[ "$dry" = 1 ] && echo "# dry run: nothing submitted. Commands:" >&2
dep="$after"; first=1
for s in $steps; do
  [ "$s" = finetune ] && [ "$(getkv BUILD_ONLY)" = 1 ] && { kind=cpu; ng=0; t="${t:-01:00:00}"; } || case "$s" in
    dog|import|filter) kind=cpu; ng=0 ;; *) kind=gpu; ng="$gpus" ;; esac
  jid="$(submit_one "$s" "$kind" "$ng" "$dep")" || { [ $first = 1 ] || echo "NOTE: earlier jobs in this chain were already submitted" >&2; exit 1; }
  echo "$s $jid"
  if [ "$dry" != 1 ]; then
    record "jobs.$s" "$jid"
    [ $first = 1 ] && { record status submitted; record jolt_project "$JPROJ"; record log_dir "$logdir"; }
  fi
  first=0
  [ "$SCHEDULER" = slurm ] && dep="$jid"
done
exit 0
