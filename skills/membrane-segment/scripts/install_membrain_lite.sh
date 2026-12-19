#!/bin/bash
#SBATCH --job-name=membrain_lite_install
#SBATCH --nodes=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=01:00:00
# install_membrain_lite.sh - install membrain-lite (https://github.com/jtcarrion/membrain-lite, public domain).
#
#   install_membrain_lite.sh --prefix DIR [--ref COMMIT|TAG|main] [--python PYTHON>=3.10] [--env-python PYTHON]
#                            [--torch-index URL] [--ignore-pip-config] [--no-test] [--dry-run] [-h]
#
# 1. clones the repo into DIR/src at the version tested with this skill (versions.sh); the model weights are in it
# 2. makes DIR/venv with torch, numpy, scipy, mrcfile and matplotlib (several GB), or uses an existing Python that has
#    them: --env-python (nothing is installed into it)
# 3. runs the package's own tests on the CPU (about 1 min), then writes DIR/VERSION and DIR/bin/membrain-lite
# --torch-index: take PyTorch from this wheel index, e.g. https://download.pytorch.org/whl/cu126 (default:
#   $TORCH_CUDA_INDEX from the config, else PyPI). Use it for an older GPU driver, or when PyPI is slow: the download is
#   several GB, and at 1 MB/s from PyPI it does not fit in the hour.
# Use a NEW --prefix per version, so running projects keep theirs. A re-run resumes after a network error. Needs
# internet (GitHub, PyPI). Run it as a CPU job:
#   source <skill>/scripts/_lib/cryoet_config.sh
#   cryoet_submit cpu 0 01:00:00 <skill>/scripts/install_membrain_lite.sh --prefix <DIR>
set -o pipefail
# under sbatch this file runs from a spool copy: CRYOET_LIB (set by cryoet_submit) points back to the skill
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; [ -f "$HERE/versions.sh" ] || HERE="${CRYOET_LIB:-$HERE/_lib}/.."
usage() { sed -n '7,22p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }
fail() { echo "ERROR: $*" >&2; exit 1; }
source "$HERE/versions.sh" || exit 2
[ -f "$HERE/_lib/cryoet_config.sh" ] && source "$HERE/_lib/cryoet_config.sh" 2>/dev/null
prefix=""; ref="$MEMBRAIN_LITE_TESTED_COMMIT"; py=""; envpy=""; idx="${TORCH_CUDA_INDEX:-}"; dry=0; test=1
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) prefix="$2"; shift 2 ;;
    --ref) ref="$2"; shift 2 ;;
    --python) py="$2"; shift 2 ;;
    --env-python) envpy="$2"; shift 2 ;;
    --torch-index) idx="$2"; shift 2 ;;
    --ignore-pip-config) export PIP_CONFIG_FILE=/dev/null; shift ;;
    --no-test) test=0; shift ;;
    --dry-run) dry=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done
[ -n "$prefix" ] || { echo "ERROR: --prefix DIR is required" >&2; exit 2; }
case "$prefix" in /*) ;; *) prefix="$(pwd)/$prefix" ;; esac
ok_py() { "$1" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; }
if [ -z "$envpy" ]; then
  if [ -z "$py" ]; then
    for c in python3.13 python3.12 python3.11 python3.10 python3 "${CRYOET_PYTHON:-}"; do
      [ -n "$c" ] && command -v "$c" >/dev/null 2>&1 && ok_py "$c" && { py="$(command -v "$c")"; break; }
    done
  fi
  [ -n "$py" ] && ok_py "$py" || { echo "ERROR: no Python >= 3.10 with venv found; give one with --python (any conda env's python works)" >&2; exit 3; }
fi
echo "membrain-lite: ref $ref into $prefix, ${envpy:+existing environment $envpy}${py:+new venv from $py}"
if [ "$dry" = 1 ]; then
  echo "  git clone $MEMBRAIN_LITE_REPO_URL $prefix/src && git -C $prefix/src checkout $ref"
  [ -z "$envpy" ] && echo "  $py -m venv $prefix/venv && $prefix/venv/bin/pip install ${idx:+--index-url $idx torch && $prefix/venv/bin/pip install }-r $prefix/src/requirements.txt"
  [ "$test" = 1 ] && echo "  python $prefix/src/tests/test_smoke.py   (CPU)"
  echo "  config line: MEMBRAIN_LITE_BIN=\"$prefix/bin/membrain-lite\""
  exit 0
fi
command -v git >/dev/null 2>&1 || { echo "ERROR: git not on PATH" >&2; exit 3; }
mkdir -p "$prefix/bin" || exit 1
if [ -d "$prefix/src/.git" ]; then git -C "$prefix/src" fetch -q --tags origin || fail "git fetch failed (no internet here?)"
else git clone -q "$MEMBRAIN_LITE_REPO_URL" "$prefix/src" || fail "git clone failed (no internet here?)"; fi
# a branch name means its newest public commit; a tag or commit is taken as is
if git -C "$prefix/src" show-ref -q --verify "refs/remotes/origin/$ref"; then ref="origin/$ref"; fi
git -C "$prefix/src" checkout -q --detach "$ref" || fail "git checkout $ref failed"
COMMIT="$(git -C "$prefix/src" rev-parse HEAD)"
if [ -z "$envpy" ]; then
  [ -x "$prefix/venv/bin/python" ] || "$py" -m venv "$prefix/venv" || fail "venv creation failed"
  envpy="$prefix/venv/bin/python"
  # on its own index, or pip would still prefer a newer torch from PyPI
  [ -z "$idx" ] || "$envpy" -m pip install -q --index-url "$idx" torch || fail "pip could not install torch from $idx"
  "$envpy" -m pip install -q -r "$prefix/src/requirements.txt" || fail "pip install failed (run the same command again to resume)"
fi
TORCH="$("$envpy" -c 'import torch, scipy, mrcfile, matplotlib; print("torch", torch.__version__, "cuda build", torch.version.cuda)')" \
  || fail "$envpy lacks torch, scipy, mrcfile or matplotlib"
echo "$TORCH"
if [ "$test" = 1 ]; then "$envpy" "$prefix/src/tests/test_smoke.py" || fail "the package's own tests failed"; fi
cat > "$prefix/bin/membrain-lite" <<EOV
#!/bin/sh
# written by install_membrain_lite.sh
exec "$envpy" "$prefix/src/scripts/fastmem.py" "\$@"
EOV
chmod +x "$prefix/bin/membrain-lite"; "$prefix/bin/membrain-lite" segment --help >/dev/null || fail "membrain-lite does not run"
cat > "$prefix/VERSION" <<EOV
repo=$MEMBRAIN_LITE_REPO_URL
ref=$ref
commit=$COMMIT
describe=$(git -C "$prefix/src" describe --tags --always)
python=$envpy
torch=$TORCH
installed=$(date -Iseconds 2>/dev/null || date)
EOV
echo "installed membrain-lite $(git -C "$prefix/src" describe --tags --always) ($COMMIT)"
echo "Add this line to the cryoet-skills config:"
echo "MEMBRAIN_LITE_BIN=\"$prefix/bin/membrain-lite\""
