#!/usr/bin/env python3
"""cross_scores.py - is the TARGET's detail what scores? (tm-pick-particles, gate 5)

  "$CRYOET_PYTHON" cross_scores.py --tmproc <TMPROC> --angpix 10 --target groel_mirror \
      --others groel_shape groel_cyl ctrl [--ref known.star --ref-angpix 10] [--exclude ...] [--top 50] [--series ...]

Reads each run's saved _corr volume (needs the corr volumes; do not run TM with --dont_save_corr) and prints the
mean score of EVERY run at the same positions: the target's top-K peaks (gold and --exclude removed), each other
run's top-K peaks, --ref particles, and random positions. Specific signal looks like: at the target's own peaks the
target scores clearly above its shape-only and cylinder nulls (and above what those nulls score at random). If the
shape null scores the same as the target at the target's peaks, the molecular detail adds nothing: the hits are
generic blobs of the right size. --mask restricts every peak set and the random positions to a compartment.
"""
import argparse, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tm_common import RegionMask, coords_by_ts, corr_volume, gold_positions, near, series_with, tm_peaks, tomo_dims

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--tmproc", required=True); ap.add_argument("--angpix", type=float, required=True)
ap.add_argument("--target", required=True); ap.add_argument("--others", nargs="+", required=True)
ap.add_argument("--ref"); ap.add_argument("--ref-angpix", type=float)
ap.add_argument("--exclude", nargs="*", default=[]); ap.add_argument("--exclude-angpix", type=float, default=None)
ap.add_argument("--exclude-A", type=float, default=120); ap.add_argument("--gold-A", type=float, default=100)
ap.add_argument("--top", type=int, default=50); ap.add_argument("--series", nargs="*")
ap.add_argument("--mask", help="compartment mask path with {ts}: peak and random sets restricted to inside")
ap.add_argument("--mask-flip-z", action="store_true")
a = ap.parse_args(); A = a.angpix; runs = [a.target] + a.others
ref = coords_by_ts(a.ref, a.ref_angpix, A) if a.ref else {}
excl = [coords_by_ts(f, a.exclude_angpix or A, A) for f in a.exclude]
series = a.series or series_with(a.tmproc, A, [a.target])
acc = {}  # set name -> run -> list of values
rng = np.random.default_rng(1); mask = RegionMask(a.mask, a.mask_flip_z) if a.mask else None
for ts in series:
    vols = {r: corr_volume(a.tmproc, ts, A, r) for r in runs}
    miss = [r for r, v in vols.items() if v is None]
    if miss: print(f"{ts}: missing corr volume(s) {miss} - skipped"); continue
    dims = tomo_dims(a.tmproc, ts, A); gold = gold_positions(a.tmproc, ts, A)
    ex = [e[ts] for e in excl if ts in e]; ex = np.vstack(ex) if ex else np.zeros((0, 3))
    sets = {"random": rng.uniform([2, 2, 2], dims - 2, (20000 if mask else 1000, 3))}
    inside = (lambda p: mask.inside(ts, p, A, dims)) if mask else (lambda p: None)
    if mask and inside(sets["random"]) is not None: sets["random"] = sets["random"][inside(sets["random"])][:1000]
    if ts in ref: sets["ref particles"] = ref[ts]
    for r in runs:
        p = tm_peaks(a.tmproc, ts, A, r)
        if p is None: continue
        xyz = p[0]; k = ~near(xyz, gold, a.gold_A / A) & ~near(xyz, ex, a.exclude_A / A)
        ins = inside(xyz)
        if ins is not None: k &= ins
        sets[f"top{a.top} {r}"] = xyz[k][: a.top]
    for sname, xyz in sets.items():
        i = np.clip(np.round(xyz).astype(int), 0, (dims - 1).astype(int))
        for r, v in vols.items(): acc.setdefault(sname, {}).setdefault(r, []).extend(np.asarray(v[i[:, 2], i[:, 1], i[:, 0]]).tolist())
w = max(10, max(len(r) for r in runs) + 1)
print(f"mean score of each run (columns) at each position set (rows); {len(series)} series, {A:g} A/px")
print(f"{'positions':24s}" + "".join(f"{r[:w-1]:>{w}s}" for r in runs) + "   n")
for sname, d in acc.items():
    print(f"{sname[:24]:24s}" + "".join(f"{np.mean(d[r]):{w}.2f}" for r in runs) + f"   {len(d[runs[0]])}")
t = acc.get(f"top{a.top} {a.target}")
if t:
    print("\ntarget minus each null at the target's own peaks (paired):")
    for r in a.others:
        dd = np.array(t[a.target]) - np.array(t[r]); print(f"  {a.target} - {r}: {dd.mean():+.3f} (positive in {int((dd > 0).sum())}/{len(dd)})")
