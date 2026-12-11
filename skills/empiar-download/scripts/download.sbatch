#!/bin/bash
#SBATCH --job-name=empiar_dl
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=24:00:00
# =============================================================================
# download.sbatch - resumable, multi-stream rsync of a selected part of an EMPIAR entry, then byte-exact verify.
#
#   source "${CLAUDE_SKILL_DIR}/scripts/_lib/cryoet_config.sh"
#   ENTRY=<id> PREFIX=data/ DEST=<proj>/raw_data LISTS=<proj>/manifest/download_lists LOGS=<proj>/logs \
#   CRYOET_SBATCH_OPTS="--job-name=empiar<id>_dl -o <proj>/logs/download-%j.out -e <proj>/logs/download-%j.err" \
#     cryoet_submit transfer 0 24:00:00 "${CLAUDE_SKILL_DIR}/scripts/download.sbatch"
#   (SCHEDULER=none: runs the same script in the background on this machine.)
#
# Env: ENTRY, DEST, LISTS, LOGS (required); PREFIX (source = world_availability/<ENTRY>/<PREFIX>, default empty);
#      RSYNC_TRIES (5). Lists come from select_files.py: list_meta.txt + list_big_<i>.txt (one rsync stream each,
#      run in parallel) and expected.tsv (verify). rsync --partial resumes interrupted files and skips complete ones,
#      so re-submitting after a timeout or failure only fetches what is missing.
# Exit 0 only if every stream succeeded AND every expected file has its exact byte size.
# =============================================================================
set -uo pipefail
source "$CRYOET_LIB/cryoet_config.sh" || exit 2
: "${ENTRY:?ENTRY not set}" "${DEST:?DEST not set}" "${LISTS:?LISTS not set}" "${LOGS:?LOGS not set}"
PREFIX="${PREFIX:-}"
TRIES="${RSYNC_TRIES:-5}"
SRC="rsync://ftp.ebi.ac.uk/empiar/world_availability/${ENTRY}/${PREFIX}"
JOB="${SLURM_JOB_ID:-$$}"
PY="${CRYOET_PYTHON:-python3}"
command -v rsync >/dev/null 2>&1 || { echo "rsync not found on $(hostname)"; exit 2; }
[ -s "$LISTS/expected.tsv" ] || { echo "no $LISTS/expected.tsv (run select_files.py first)"; exit 2; }
mkdir -p "$DEST" "$LOGS"
RSYNC_OPTS=(-lt --partial --timeout=600 --contimeout=60 --info=stats2 --no-motd)

run_stream () {   # $1 list file, $2 label
  local list="$1" label="$2" attempt=1 rc=1
  while [ "$attempt" -le "$TRIES" ]; do
    echo "[$(date -Is)] $label attempt $attempt"
    rsync "${RSYNC_OPTS[@]}" --files-from="$list" "$SRC" "$DEST/" >> "$LOGS/dl_${JOB}_${label}.log" 2>&1
    rc=$?
    [ "$rc" -eq 0 ] && break
    echo "[$(date -Is)] $label rsync rc=$rc, retrying in 60 s"
    sleep 60
    attempt=$((attempt + 1))
  done
  echo "[$(date -Is)] $label finished rc=$rc"
  return "$rc"
}

echo "[$(date -Is)] EMPIAR-${ENTRY} on $(hostname) (job $JOB): $SRC -> $DEST"
pids=(); labels=()
for list in "$LISTS"/list_meta.txt "$LISTS"/list_big_*.txt; do
  [ -s "$list" ] || continue
  label="$(basename "$list" .txt)"; label="${label#list_}"
  run_stream "$list" "$label" & pids+=($!); labels+=("$label")
done
[ "${#pids[@]}" -gt 0 ] || { echo "no non-empty lists in $LISTS"; exit 2; }
fail=0
for i in "${!pids[@]}"; do
  wait "${pids[$i]}"; rc=$?
  [ "$rc" -eq 0 ] || { echo "STREAM FAILED: ${labels[$i]} rc=$rc (see $LOGS/dl_${JOB}_${labels[$i]}.log)"; fail=1; }
done
echo "[$(date -Is)] streams done (fail=$fail); verifying against $LISTS/expected.tsv"
"$PY" -I "$CRYOET_LIB/../verify_download.py" "$LISTS/expected.tsv" "$DEST"; vrc=$?
[ "$vrc" -eq 0 ] || fail=1
echo "[$(date -Is)] done (fail=$fail)"
exit "$fail"
