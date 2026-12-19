#!/bin/bash
#SBATCH --job-name=dogpick_install
#SBATCH --nodes=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:30:00
# install_dogpick.sh - install the DoG particle picker (https://github.com/jtcarrion/dog-picker, GPL-3.0) in its own venv.
#
#   install_dogpick.sh --prefix DIR [--ref COMMIT|main] [--python PYTHON>=3.10] [--ignore-pip-config] [--dry-run] [-h]
#
# CPU only, nothing to compile (numpy, scipy, mrcfile); a few minutes. --ref defaults to the commit tested with this
# skill (versions.sh). --python defaults to the first Python >= 3.10 among python3.13..3.10, python3 and $CRYOET_PYTHON.
# Names: the repository is "dog-picker", the package and command are "dogpick". It is NOT on PyPI.
# Use a new --prefix per version, so running projects keep theirs. Needs internet (GitHub, PyPI). Run it as a CPU job:
#   source <skill>/scripts/_lib/cryoet_config.sh
#   cryoet_submit cpu 0 00:30:00 <skill>/scripts/install_dogpick.sh --prefix <DIR>
set -o pipefail
# under sbatch this file runs from a spool copy: CRYOET_LIB (set by cryoet_submit) points back to the skill
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; [ -f "$HERE/versions.sh" ] || HERE="${CRYOET_LIB:-$HERE/_lib}/.."
usage() { sed -n '7,16p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }
prefix=""; ref=""; py=""; dry=0
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) prefix="$2"; shift 2 ;;
    --ref) ref="$2"; shift 2 ;;
    --python) py="$2"; shift 2 ;;
    --ignore-pip-config) export PIP_CONFIG_FILE=/dev/null; shift ;;
    --dry-run) dry=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done
[ -n "$prefix" ] || { echo "ERROR: --prefix DIR is required" >&2; exit 2; }
case "$prefix" in /*) ;; *) prefix="$(pwd)/$prefix" ;; esac
source "$HERE/versions.sh" || exit 2
ref="${ref:-$DOGPICK_TESTED_COMMIT}"
ok_py() { "$1" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; }
if [ -z "$py" ]; then
  for c in python3.13 python3.12 python3.11 python3.10 python3 "${CRYOET_PYTHON:-}"; do
    [ -n "$c" ] && command -v "$c" >/dev/null 2>&1 && ok_py "$c" && { py="$(command -v "$c")"; break; }
  done
fi
[ -n "$py" ] && ok_py "$py" || { echo "ERROR: no Python >= 3.10 with venv found; give one with --python (any conda env's python works)" >&2; exit 3; }
echo "DoG picker: ref $ref, python $py, into $prefix"
if [ "$dry" = 1 ]; then
  echo "  $py -m venv $prefix/venv"
  echo "  $prefix/venv/bin/pip install 'dogpick @ git+$DOGPICK_REPO_URL@$ref'"
  echo "  config line: DOGPICK_BIN=\"$prefix/venv/bin/dogpick\""
  exit 0
fi
command -v git >/dev/null 2>&1 || { echo "ERROR: git not on PATH" >&2; exit 3; }
mkdir -p "$prefix" || exit 1
[ -x "$prefix/venv/bin/python" ] || "$py" -m venv "$prefix/venv" || { echo "ERROR: venv creation failed" >&2; exit 1; }
"$prefix/venv/bin/python" -m pip install -q --upgrade pip || { echo "ERROR: pip upgrade failed (no internet here?)" >&2; exit 1; }
"$prefix/venv/bin/python" -m pip install -q --force-reinstall "dogpick @ git+$DOGPICK_REPO_URL@$ref" \
  || { echo "ERROR: install failed" >&2; exit 1; }
COMMIT="$("$prefix/venv/bin/python" -c 'import json; from importlib.metadata import distribution as d
print(json.loads(d("dogpick").read_text("direct_url.json"))["vcs_info"]["commit_id"])')" || { echo "ERROR: no commit recorded" >&2; exit 1; }
"$prefix/venv/bin/dogpick" pyramid --help >/dev/null || { echo "ERROR: dogpick does not run" >&2; exit 1; }
cat > "$prefix/VERSION" <<EOV
repo=$DOGPICK_REPO_URL
ref=$ref
commit=$COMMIT
version=$("$prefix/venv/bin/dogpick" --version)
installed=$(date -Iseconds 2>/dev/null || date)
EOV
echo "installed $(cat "$prefix/VERSION" | grep version=) commit $COMMIT"
echo "Add this line to the cryoet-skills config:"
echo "DOGPICK_BIN=\"$prefix/venv/bin/dogpick\""
