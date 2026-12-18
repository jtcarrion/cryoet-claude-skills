#!/bin/bash
#SBATCH --job-name=jolt_install
#SBATCH --nodes=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=03:00:00
# install_jolt.sh - public install of JOLT (https://github.com/jtcarrion/jolt) + its Topaz env + Topaz-Tilt weights.
#
#   install_jolt.sh --prefix DIR [--ref COMMIT|TAG|main] [--cuda 12.4] [--no-topaz] [--topaz-bin PATH]
#                   [--ignore-pip-config] [--dry-run] [-h]
#
# What it does (each step is skipped if its result already exists, so a re-run resumes after e.g. a network error):
#   1. git clone https://github.com/jtcarrion/jolt.git DIR/src, check out --ref (default: the commit tested with
#      this skill, versions.sh), record the commit. Use a NEW --prefix per version, so running projects keep theirs
#   2. create the conda env DIR/env from the repo's environment.yml (mamba if on PATH, else conda)
#   3. pip install --no-deps DIR/src into it (NON-editable: later edits/pulls of src/ do not leak into the install)
#      (the package is "jolt-cryoet"; "jolt" on PyPI is an unrelated project: never `pip install jolt`)
#   4. create the Topaz env DIR/topaz (conda-forge python 3.10 + CUDA PyTorch, pip topaz-em==0.3.18), as JOLT's
#      installation docs say; skip with --no-topaz and give an existing one with --topaz-bin
#   5. download topaz_tilt_generalist_v2_ep20.sav from Zenodo 10.5281/zenodo.24144234 into DIR/weights, verify md5
#   6. write DIR/VERSION and DIR/activate.sh, then print the config lines to paste (JOLT_ENV, JOLT_WEIGHTS, ...)
#
# --cuda V   sets CONDA_OVERRIDE_CUDA=V for the solve: needed when building on a machine without a GPU (a login or
#            CPU node); use the CUDA version the GPU nodes' driver supports. Without it conda detects the local GPU.
# --ignore-pip-config  sets PIP_CONFIG_FILE=/dev/null (a personal pip.conf with an unreachable extra index breaks the
#            pip part of the solve; only PyPI and conda-forge are needed).
# --dry-run  prints the plan (commands) and exits without touching anything.
#
# The conda solve is heavy (several GB, 20-60 min): run it as a CPU job, not on a login node, e.g.
#   source <skill>/scripts/_lib/cryoet_config.sh
#   cryoet_submit cpu 0 03:00:00 <skill>/scripts/install_jolt.sh --prefix <DIR> --cuda 12.4
# The job needs internet access (GitHub, conda-forge, PyPI, Zenodo). Exit code is non-zero on any failed step.
set -o pipefail

usage() { sed -n '7,32p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

# under sbatch this file runs from a spool copy: CRYOET_LIB (set by cryoet_submit) points back to the skill
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; [ -f "$HERE/versions.sh" ] || HERE="${CRYOET_LIB:-$HERE/_lib}/.."
source "$HERE/versions.sh" || exit 2
REPO_URL="$JOLT_REPO_URL"
WEIGHTS_NAME="topaz_tilt_generalist_v2_ep20.sav"
WEIGHTS_URL="https://zenodo.org/api/records/24144234/files/${WEIGHTS_NAME}/content"
WEIGHTS_MD5="8db7b1192c76cbf5c06e17c576c81a15"
TOPAZ_VERSION="0.3.18"

prefix=""; ref="$JOLT_TESTED_COMMIT"; cuda=""; topaz=1; topaz_bin=""; dry=0; nopipcfg=0
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) prefix="$2"; shift 2 ;;
    --ref) ref="$2"; shift 2 ;;
    --cuda) cuda="$2"; shift 2 ;;
    --no-topaz) topaz=0; shift ;;
    --topaz-bin) topaz_bin="$2"; topaz=0; shift 2 ;;
    --ignore-pip-config) nopipcfg=1; shift ;;
    --dry-run) dry=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done
[ -n "$prefix" ] || { echo "ERROR: --prefix DIR is required" >&2; usage >&2; exit 2; }
case "$prefix" in /*) ;; *) prefix="$(pwd)/$prefix" ;; esac

if command -v mamba >/dev/null 2>&1; then SOLVER=mamba
elif command -v conda >/dev/null 2>&1; then SOLVER=conda
else SOLVER=""; fi

if [ "$dry" = 1 ]; then
  cat <<EOF
JOLT install plan (dry run, nothing done)
  prefix        : $prefix
  solver        : ${SOLVER:-NONE FOUND (load a conda/mamba module first)}
  CUDA override : ${cuda:-none (conda detects the GPU of the build machine)}
  1. git clone -q $REPO_URL $prefix/src && git -C $prefix/src checkout -q $ref   -> record commit
  2. ${cuda:+CONDA_OVERRIDE_CUDA=$cuda }${SOLVER:-conda} env create -y -f $prefix/src/environment.yml -p $prefix/env
  3. $prefix/env/bin/pip install --no-deps $prefix/src        (non-editable)
EOF
  if [ "$topaz" = 1 ]; then
    echo "  4. ${cuda:+CONDA_OVERRIDE_CUDA=$cuda }${SOLVER:-conda} create -y -p $prefix/topaz -c conda-forge --override-channels python=3.10 \"pytorch=*=cuda*\" torchvision numpy scipy pandas scikit-learn pillow future h5py \"tqdm>=4.65\""
    echo "     $prefix/topaz/bin/pip install --no-deps topaz-em==$TOPAZ_VERSION"
  else
    echo "  4. Topaz env: skipped (${topaz_bin:+using $topaz_bin}${topaz_bin:-JOLT_TOPAZ_BIN must point at an existing topaz})"
  fi
  cat <<EOF
  5. download $WEIGHTS_URL
       -> $prefix/weights/$WEIGHTS_NAME, md5 must be $WEIGHTS_MD5
  6. write $prefix/VERSION and $prefix/activate.sh; print config lines:
       JOLT_ENABLED="yes"  JOLT_ENV="$prefix/activate.sh"  JOLT_WEIGHTS="$prefix/weights/$WEIGHTS_NAME"  JOLT_REPO="$prefix/src"
Run it as a CPU job (cryoet_submit cpu 0 03:00:00 $0 --prefix $prefix ${cuda:+--cuda $cuda}); it needs internet access.
EOF
  exit 0
fi

[ -n "$SOLVER" ] || { echo "ERROR: neither mamba nor conda is on PATH (load your site's conda/miniforge module)" >&2; exit 3; }
command -v git >/dev/null 2>&1 || { echo "ERROR: git not on PATH" >&2; exit 3; }
[ -n "$cuda" ] && export CONDA_OVERRIDE_CUDA="$cuda"
[ "$nopipcfg" = 1 ] && export PIP_CONFIG_FILE=/dev/null
mkdir -p "$prefix" || exit 1
step() { echo; echo "== [$(date +%H:%M:%S)] $*"; }
fail() { echo "ERROR: $*" >&2; exit 1; }

# 1. source at a ref
step "1/6 source ($ref)"
if [ -d "$prefix/src/.git" ]; then
  echo "src/ exists; checking out $ref"
  git -C "$prefix/src" fetch -q --tags origin || fail "git fetch failed"
else
  git clone -q "$REPO_URL" "$prefix/src" || fail "git clone failed"
fi
git -C "$prefix/src" checkout -q "$ref" || fail "git checkout $ref failed"
# a branch name: follow the remote tip (a tag or commit is left as is)
if git -C "$prefix/src" show-ref -q --verify "refs/remotes/origin/$ref"; then
  git -C "$prefix/src" reset -q --hard "origin/$ref" || fail "could not move to origin/$ref"
fi
COMMIT="$(git -C "$prefix/src" rev-parse HEAD)" || fail "no commit"
DESCRIBE="$(git -C "$prefix/src" describe --tags --always 2>/dev/null || echo "$COMMIT")"
echo "ref $ref = commit $COMMIT ($DESCRIBE)"

# 2. env
step "2/6 conda env from environment.yml ($SOLVER)"
# python alone does not prove the env is complete: a network error in the pip part leaves one without those packages
env_ok() { "$prefix/env/bin/python" -c "import torch, mrcfile, starfile, imodmodel, pydantic, warpxmlfile" >/dev/null 2>&1; }
if env_ok; then
  echo "env/ exists and is complete; not re-solving (remove $prefix/env to rebuild)"
else
  for try in 1 2 3; do
    if [ -x "$prefix/env/bin/python" ]; then "$SOLVER" env update -q -f "$prefix/src/environment.yml" -p "$prefix/env"
    else "$SOLVER" env create -q -y -f "$prefix/src/environment.yml" -p "$prefix/env"; fi
    env_ok && break
    echo "env incomplete after try $try of 3"; [ "$try" = 3 ] || sleep 60
  done
  env_ok || fail "env build failed (see above; a refused connection is usually temporary: run the same command again)"
fi

# 3. jolt itself, non-editable
step "3/6 pip install --no-deps (non-editable)"
"$prefix/env/bin/pip" install -q --no-deps --force-reinstall "$prefix/src"; rc=$?
[ $rc = 0 ] || fail "pip install failed (rc $rc)"
JOLT_VER="$("$prefix/env/bin/jolt" --version 2>&1)"; rc=$?
[ $rc = 0 ] || fail "jolt --version failed: $JOLT_VER"
echo "$JOLT_VER"

# 4. Topaz in its own env
step "4/6 Topaz"
if [ "$topaz" = 1 ]; then
  if [ -x "$prefix/topaz/bin/topaz" ]; then
    echo "topaz/ exists"
  else
    "$SOLVER" create -q -y -p "$prefix/topaz" -c conda-forge --override-channels python=3.10 "pytorch=*=cuda*" \
      torchvision numpy scipy pandas scikit-learn pillow future h5py "tqdm>=4.65"; rc=$?
    [ $rc = 0 ] || fail "topaz env create failed (rc $rc)"
    "$prefix/topaz/bin/pip" install -q --no-deps "topaz-em==$TOPAZ_VERSION"; rc=$?
    [ $rc = 0 ] || fail "pip install topaz-em failed (rc $rc)"
  fi
  topaz_bin="$prefix/topaz/bin/topaz"
fi
TOPAZ_VER="not checked"
if [ -n "$topaz_bin" ]; then
  [ -x "$topaz_bin" ] || fail "topaz executable not found: $topaz_bin"
  TOPAZ_VER="$("$(dirname "$topaz_bin")/python" -c "import topaz, torch; print('topaz', topaz.__version__, 'torch', torch.__version__, 'cuda build', torch.version.cuda, 'gpu visible', torch.cuda.is_available())" 2>&1)"
  echo "$TOPAZ_VER"
  case "$TOPAZ_VER" in *"cuda build None"*) echo "WARNING: CPU-only PyTorch in the Topaz env: detect_2d will run ~10x slower" >&2 ;; esac
fi

# 5. weights
step "5/6 Topaz-Tilt weights (Zenodo 10.5281/zenodo.24144234, GPL-3.0)"
mkdir -p "$prefix/weights"
W="$prefix/weights/$WEIGHTS_NAME"
md5_of() {
  if command -v md5sum >/dev/null 2>&1; then md5sum "$1" | awk '{print $1}'
  else "$prefix/env/bin/python" -c "import hashlib,sys; print(hashlib.md5(open(sys.argv[1],'rb').read()).hexdigest())" "$1"; fi
}
if [ -f "$W" ] && [ "$(md5_of "$W")" = "$WEIGHTS_MD5" ]; then
  echo "weights present, md5 ok"
else
  if command -v curl >/dev/null 2>&1; then curl -fsSL --retry 3 -o "$W.part" "$WEIGHTS_URL"; rc=$?
  else wget -q -O "$W.part" "$WEIGHTS_URL"; rc=$?; fi
  [ $rc = 0 ] || fail "weights download failed (rc $rc)"
  got="$(md5_of "$W.part")"
  [ "$got" = "$WEIGHTS_MD5" ] || { rm -f "$W.part"; fail "weights md5 $got != $WEIGHTS_MD5"; }
  mv "$W.part" "$W" && echo "weights ok (md5 $WEIGHTS_MD5)"
fi

# 6. VERSION + activate.sh
step "6/6 VERSION and activate.sh"
cat > "$prefix/VERSION" <<EOF
repo=$REPO_URL
ref=$ref
commit=$COMMIT
describe=$DESCRIBE
jolt=$JOLT_VER
topaz=$TOPAZ_VER
topaz_bin=${topaz_bin:-}
weights=$W
weights_md5=$WEIGHTS_MD5
installed=$(date -Iseconds 2>/dev/null || date)
EOF
cat > "$prefix/activate.sh" <<EOF
# Activate this JOLT install (written by install_jolt.sh). Source it; do not execute.
export JOLT_HOME="$prefix"
export PATH="$prefix/env/bin:\$PATH"
${topaz_bin:+export JOLT_TOPAZ_BIN="$topaz_bin"}
EOF
echo "wrote $prefix/VERSION and $prefix/activate.sh"
cat <<EOF

JOLT $DESCRIBE ($COMMIT) installed in $prefix.
Add these lines to the cryoet-skills config (\$CRYOET_SKILLS_CONFIG, default ~/.config/cryoet-skills/config.sh):
JOLT_ENABLED="yes"
JOLT_ENV="$prefix/activate.sh"
JOLT_WEIGHTS="$W"
JOLT_REPO="$prefix/src"
EOF
[ -z "$topaz_bin" ] && echo "NOTE: no Topaz configured: set JOLT_TOPAZ_BIN (in activate.sh or the config) before jolt detect_2d"
exit 0
