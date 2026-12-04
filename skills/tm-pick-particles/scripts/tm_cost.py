#!/usr/bin/env python3
"""tm_cost.py - GPU-time estimate for WarpTools ts_template_match runs, before you submit (stdlib, Python 3.6+).

  python3 tm_cost.py --dims 803,803,401 --subdiv 3 --sym C1 --runs 4 --tomos 3          # from tomogram size in voxels
  python3 tm_cost.py --tomo <TMPROC>/reconstruction/<ts>_10.00Apx.mrc --subdiv 2 --sym C1 --runs 4 --tomos 3
  python3 tm_cost.py ... --calibrate <TMPROC>                                           # use your own measured timings

Model: time ~ voxels x orientations, orientations ~ 8x per extra --subdivisions step (2 = 15 deg, 3 = 7.5 deg,
4 = 3.75 deg) and / the number of symmetry operators (Cn: n, Dn: 2n, T 12, O 24, I 60). The template size barely
matters (correlation is FFT-based over the whole tomogram). Default anchor: one A100, 652x630x340 voxels, --subdivisions 3, C1:
1210 s per tomogram per run. --calibrate reads <TMPROC>/logs/tm_timings.tsv (written by tm_run.sbatch) and the
tomogram headers, and replaces the anchor with your GPU's measured rate. Other GPUs: scale by their FP32 FFT speed.
The estimate is +-30 %; give walltimes 1.5x the estimate.
"""
import argparse, glob, os, re, struct, sys

ANCHOR = dict(voxels=652 * 630 * 340, subdiv=3, symops=1, seconds=1210.0, source="A100, 70S C1, 7.5 deg")


def symops(s):
    s = s.strip().upper(); m = re.match(r"([CD])(\d+)$", s)
    if m: return int(m.group(2)) * (2 if m.group(1) == "D" else 1)
    return {"T": 12, "O": 24, "I": 60}.get(s[:1], 1)


def mrc_voxels(path):
    with open(path, "rb") as f: nx, ny, nz = struct.unpack("<3i", f.read(12))
    return nx * ny * nz


def rate_from(tmproc):
    """seconds per (voxel x orientation unit) from measured runs."""
    f = os.path.join(tmproc, "logs", "tm_timings.tsv")
    if not os.path.exists(f): sys.exit(f"no {f} (written by tm_run.sbatch after each run)")
    rates = []
    for line in open(f):
        p = line.rstrip("\n").split("\t")
        if len(p) < 7 or p[6] != "0": continue
        name, apx, sub, sym, nser, dt = p[0], p[1], int(p[2]), p[3], int(p[4]), float(p[5])
        tom = sorted(glob.glob(os.path.join(tmproc, "reconstruction", f"*_{apx}Apx.mrc")))
        if not tom: continue
        vox = mrc_voxels(tom[0]); units = vox * 8 ** (sub - 3) / symops(sym) * max(nser, 1)
        rates.append(dt / units); print(f"  measured {name}: {dt:.0f} s, {nser} tomogram(s), {sym}, subdiv {sub}")
    if not rates: sys.exit("no successful runs in tm_timings.tsv")
    rates.sort(); return rates[len(rates) // 2]


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
g = ap.add_mutually_exclusive_group(required=True); g.add_argument("--dims", help="X,Y,Z voxels"); g.add_argument("--tomo")
ap.add_argument("--subdiv", type=int, default=3); ap.add_argument("--sym", default="C1")
ap.add_argument("--runs", type=int, default=1, help="templates (runs) with these settings"); ap.add_argument("--tomos", type=int, default=1)
ap.add_argument("--gpus", type=int, default=1); ap.add_argument("--calibrate", metavar="TMPROC")
a = ap.parse_args()
vox = 1
if a.tomo: vox = mrc_voxels(a.tomo)
else:
    for x in a.dims.split(","): vox *= int(x)
rate = rate_from(a.calibrate) if a.calibrate else ANCHOR["seconds"] / ANCHOR["voxels"]
src = f"measured in {a.calibrate}" if a.calibrate else ANCHOR["source"]
per = rate * vox * 8 ** (a.subdiv - 3) / symops(a.sym)
tot = per * a.runs * a.tomos
deg = {1: 30, 2: 15, 3: 7.5, 4: 3.75, 5: 1.875}.get(a.subdiv, "?")
print(f"{vox / 1e6:.0f} M voxels, {deg} deg, {a.sym}: {per / 60:.1f} GPU-min per tomogram per run (rate: {src})")
print(f"{a.runs} run(s) x {a.tomos} tomogram(s) = {tot / 3600:.2f} GPU-h; on {a.gpus} GPU(s) ~{tot / 60 / a.gpus:.0f} min wall "
      f"-> walltime >= {1.5 * tot / 60 / a.gpus:.0f} min")
