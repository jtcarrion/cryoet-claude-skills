#!/usr/bin/env python3
"""check_contrast.py - is protein density BRIGHT or DARK in these tomograms? (tm-pick-particles, gate 1)

WarpTools ts_template_match reads <processing>/reconstruction/<ts>_<A>Apx.mrc as it is and correlates it with a
positive-density template, so it needs BRIGHT protein (ts_reconstruct without --dont_invert). On dark tomograms it
finds the wrong things without any error.

Two independent tests per tomogram:
  tails  dense objects (gold beads, membranes edges) dominate the extreme tail: compare the 0.001 % and 99.999 %
         z-score tails and the voxel counts beyond -/+ 8 SD on a strided sample. Strongly asymmetric -> verdict.
  ref    optional --ref STAR of known particles (same frame, --ref-angpix): mean density in a sphere at each particle
         vs at random positions. Particles brighter than random -> BRIGHT.
Verdict per tomogram: BRIGHT / DARK / UNCLEAR. Exit 0 all BRIGHT, 1 any DARK or conflicting, 2 otherwise unclear.
The ref test is a Welch t of per-particle sphere means vs random (|t| >= --t-min); lamellae without gold need it.

  "$CRYOET_PYTHON" check_contrast.py --tomo <dir>/reconstruction/<ts>_10.00Apx.mrc [...] [--ref ref.star --ref-angpix 10]
"""
import argparse, json, os, sys
import numpy as np, mrcfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tm_common import ts_of

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--tomo", nargs="+", required=True)
ap.add_argument("--ref", help="STAR of known particle centres (rlnCoordinateX/Y/Z, rlnMicrographName)")
ap.add_argument("--ref-angpix", type=float, help="pixel size of --ref coordinates (A)")
ap.add_argument("--radius-A", type=float, default=60.0, help="sphere radius for the ref test (A)")
ap.add_argument("--stride", type=int, default=2)
ap.add_argument("--t-min", type=float, default=4.0, help="|Welch t| of particles vs random needed for a verdict")
ap.add_argument("--json")
a = ap.parse_args()


def star(path):
    cols, rows = [], []
    for l in open(path):
        s = l.strip()
        if s.startswith("_rln"): cols.append(s.split()[0])
        elif s and not s.startswith(("data_", "loop_", "#", "_")): rows.append(s.split())
    return {c: i for i, c in enumerate(cols)}, rows


ref = None
if a.ref:
    if not a.ref_angpix: sys.exit("--ref needs --ref-angpix")
    ref = star(a.ref)
res, allbright = [], True
for t in a.tomo:
    m = mrcfile.mmap(t, permissive=True); apx = float(m.voxel_size.x)
    d = np.asarray(m.data[:: a.stride * 2, :: a.stride, :: a.stride], dtype=np.float32)
    z = (d - np.median(d)) / d.std()
    lo, hi = float(np.percentile(z, 0.001)), float(np.percentile(z, 99.999))
    nlo, nhi = int((z < -8).sum()), int((z > 8).sum())
    v_tail = "BRIGHT" if (hi > 1.5 * -lo and nhi > 3 * max(nlo, 1)) else "DARK" if (-lo > 1.5 * hi and nlo > 3 * max(nhi, 1)) else "UNCLEAR"
    r = dict(tomo=t, angpix=apx, tail_lo=round(lo, 1), tail_hi=round(hi, 1), n_below_8sd=nlo, n_above_8sd=nhi, tails=v_tail)
    if ref:
        i, rows = ref; name = ts_of(t)
        pts = np.array([[float(x[i[f"_rlnCoordinate{q}"]]) for q in "XYZ"] for x in rows
                        if ts_of(x[i["_rlnMicrographName"]]) == name]).reshape(-1, 3) * a.ref_angpix / apx
        if len(pts):
            full = m.data; nz, ny, nx = full.shape; rr = max(1, int(a.radius_A / apx))
            def mean_at(p):
                x, y, zz = np.round(p).astype(int)
                if min(x - rr, y - rr, zz - rr) < 0 or x + rr >= nx or y + rr >= ny or zz + rr >= nz: return np.nan
                return float(np.asarray(full[zz - rr:zz + rr + 1, y - rr:y + rr + 1, x - rr:x + rr + 1]).mean())
            g = np.random.default_rng(0); rnd = g.uniform([rr, rr, rr], [nx - rr - 1, ny - rr - 1, nz - rr - 1], (max(200, len(pts)), 3))
            vp = np.array([mean_at(p) for p in pts]); vr = np.array([mean_at(p) for p in rnd]); vp, vr = vp[np.isfinite(vp)], vr[np.isfinite(vr)]
            sd = float(full[::4, ::4, ::4].std()); dz = (vp.mean() - vr.mean()) / sd
            tw = (vp.mean() - vr.mean()) / np.sqrt(vp.var(ddof=1) / len(vp) + vr.var(ddof=1) / len(vr))   # Welch t
            r.update(ref_n=int(len(vp)), ref_minus_random_sd=round(float(dz), 3), ref_t=round(float(tw), 1),
                     ref="BRIGHT" if tw > a.t_min else "DARK" if tw < -a.t_min else "UNCLEAR")
    votes = {r["tails"], r.get("ref", r["tails"])} - {"UNCLEAR"}
    r["verdict"] = votes.pop() if len(votes) == 1 else ("CONFLICT" if len(votes) > 1 else "UNCLEAR")
    allbright &= r["verdict"] == "BRIGHT"; res.append(r)
    print(f"{os.path.basename(t)}: tails {lo:+.1f}/{hi:+.1f} SD, beyond 8 SD {nlo} dark / {nhi} bright -> {v_tail}"
          + (f"; ref ({r['ref_n']}): {r['ref_minus_random_sd']:+.3f} SD vs random, t {r['ref_t']:+.1f} -> {r['ref']}" if "ref" in r else "") + f"  => {r['verdict']}")
anydark = any(r["verdict"] in ("DARK", "CONFLICT") for r in res)
print("ALL BRIGHT: template matching can read these tomograms" if allbright else
      "DARK (or conflicting) tomograms: reconstruct for TM without --dont_invert (recon_for_tm.sbatch)" if anydark else
      "UNCLEAR: no gold tail and no (or too few) known particles - add --ref <known positions>; the positive control decides")
if a.json: json.dump(res, open(a.json, "w"), indent=1)
sys.exit(0 if allbright else 1 if anydark else 2)   # 0 bright, 1 dark/conflict, 2 unclear
