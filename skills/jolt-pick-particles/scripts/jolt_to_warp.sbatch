#!/bin/bash
#SBATCH --job-name=jolt_to_warp
#SBATCH --nodes=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=128G
#SBATCH --time=06:00:00
# =============================================================================
# jolt_to_warp.sbatch - take JOLT's refined alignment back into Warp: ts_ctf, then ts_reconstruct, on the XML copies
# written by `jolt joint_optimize --write_xml` (WRITE_XML=1). The original Warp project is not changed.
#   cryoet_submit gpu 1 06:00:00 <skill>/scripts/jolt_to_warp.sbatch KEY=VALUE ...
# Required: JPROJ=<jolt project> (or XML_DIR=<.../warp_xml>), WARP_SETTINGS=<tilt-series .settings of the project>,
#           ANGPIX=<tomogram A/px>, CTF_ARGS="<the ts_ctf options the project was processed with>"
# Optional: TOMOSTAR_DIR (default <settings dir>/tomostar), RECON_ARGS (e.g. "--dont_invert --deconv"; use the same as
#           for the original tomograms so they can be compared), STEPS="ctf recon" (default), PERDEVICE (1)
# Only the series that HAVE an XML are passed to Warp (--input_data). Without that, Warp also processes the other series
# of the project, unaligned, and still reports success.
# =============================================================================
set -o pipefail
for kv in "$@"; do
  case "$kv" in [A-Z]*=*) export "${kv?}" ;; *) echo "ERROR: argument '$kv' is not KEY=VALUE" >&2; exit 2 ;; esac
done
source "${CRYOET_LIB:?CRYOET_LIB not set - submit with cryoet_submit}/cryoet_config.sh" || exit 2
XML_DIR="${XML_DIR:-${JPROJ:+$JPROJ/joint_optimize/warp_xml}}"
: "${XML_DIR:?JPROJ= or XML_DIR= required}" "${WARP_SETTINGS:?WARP_SETTINGS= required}" "${ANGPIX:?ANGPIX= required}"
STEPS="${STEPS:-ctf recon}"
case " $STEPS " in *" ctf "*) : "${CTF_ARGS:?CTF_ARGS= required: the ts_ctf options used for this project}" ;; esac
TOMOSTAR_DIR="${TOMOSTAR_DIR:-$(dirname "$WARP_SETTINGS")/tomostar}"
[ -f "$WARP_SETTINGS" ] || { echo "ERROR: no settings file $WARP_SETTINGS" >&2; exit 2; }
ls "$XML_DIR"/*.xml >/dev/null 2>&1 || { echo "ERROR: no XMLs in $XML_DIR (run joint_optimize with WRITE_XML=1; see its log for skipped series)" >&2; exit 2; }
stars=(); missing=0
for x in "$XML_DIR"/*.xml; do
  s="$TOMOSTAR_DIR/$(basename "$x" .xml).tomostar"
  if [ -f "$s" ]; then stars+=("$s"); else echo "ERROR: no $s" >&2; missing=1; fi
done
[ "$missing" = 0 ] || exit 2
echo "${#stars[@]} tilt series with a JOLT alignment: $(for s in "${stars[@]}"; do basename "$s" .tomostar; done | tr '\n' ' ')"
cryoet_activate warp || { echo "ERROR: could not activate WarpTools" >&2; exit 3; }
common=(--settings "$WARP_SETTINGS" --input_processing "$XML_DIR" --output_processing "$XML_DIR" --input_data "${stars[@]}"
        --perdevice "${PERDEVICE:-1}" --task_dir "$XML_DIR/tasks_${SLURM_JOB_ID:-$$}")   # own queue folder per job
run() { echo; echo "+ $*"; "$@" || { echo "ERROR: $2 failed" >&2; exit 1; }; }
# shellcheck disable=SC2086
case " $STEPS " in *" ctf "*) run WarpTools ts_ctf "${common[@]}" $CTF_ARGS ;; esac
# shellcheck disable=SC2086
case " $STEPS " in *" recon "*)
  run WarpTools ts_reconstruct "${common[@]}" --angpix "$ANGPIX" ${RECON_ARGS:-}
  n=$(find "$XML_DIR/reconstruction" -maxdepth 1 -name '*Apx.mrc' 2>/dev/null | wc -l)
  echo "tomograms: $n of ${#stars[@]} series in $XML_DIR/reconstruction"
  [ "$n" -ge "${#stars[@]}" ] || { echo "ERROR: some tomograms are missing" >&2; exit 1; } ;;
esac
echo "done. Next: check_picks.py on these tomograms, then ts_export_particles with --input_processing $XML_DIR and the same --input_data"
