#!/usr/bin/env python3
"""angle_check.py - do TM orientations agree with REFINED orientations of the same particles? (tm-pick-particles)

  "$CRYOET_PYTHON" angle_check.py --tmproc <TMPROC> --angpix 10 --runs target target_shape \
      --data <Refine3D>/run_data.star --data-angpix <A/px of its coordinates> [--series ...] [--match-A 40] [--n-factor 4]

Refined particles (coordinates x --data-angpix minus rlnOrigin*Angst if present) are matched to the nearest TM peak
within --match-A among the top --n-factor x N peaks of each series; the rotation between the two orientations (RELION
ZYZ Euler) is compared with the same peaks paired with SHUFFLED refined orientations (empirical chance, keeps
preferred orientations) and with uniform chance (P(<30 deg) = 0.75 %). Agreement far above shuffled = TM sees the
target's orientation, not only a blob. A second cluster near 180 deg = pseudo-symmetric flips (e.g. a dyad).
Only comparable when the TM template is in the frame of the refined map (the refined map itself, or a null made from
it such as _shape); EMDB templates and mirrored templates have their own frame - their rows are sanity checks only.
Checked on one dataset (nucleosomes, 10 A/px, 15 deg): template 106/361 within 30 deg vs 7/361 shuffled.
"""
import argparse, os, sys
import numpy as np
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tm_common import read_star, series_with, tomo_dims, ts_of

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--tmproc", required=True); ap.add_argument("--angpix", type=float, required=True)
ap.add_argument("--runs", nargs="+", required=True); ap.add_argument("--data", required=True)
ap.add_argument("--data-angpix", type=float, required=True); ap.add_argument("--series", nargs="*")
ap.add_argument("--match-A", type=float, default=40); ap.add_argument("--n-factor", type=float, default=4)
a = ap.parse_args()


def mats(rot, tilt, psi):
    r, t, p = (np.radians(np.asarray(x, float)) for x in (rot, tilt, psi))
    ca, sa, cb, sb, cg, sg = np.cos(r), np.sin(r), np.cos(t), np.sin(t), np.cos(p), np.sin(p)
    return np.stack([np.stack([cg * cb * ca - sg * sa, cg * cb * sa + sg * ca, -cg * sb], -1),
                     np.stack([-sg * cb * ca - cg * sa, -sg * cb * sa + cg * ca, sg * sb], -1),
                     np.stack([sb * ca, sb * sa, cb], -1)], -2)


def ang(M1, M2):
    return np.degrees(np.arccos(np.clip((np.einsum("nij,nij->n", M1, M2) - 1) / 2, -1, 1)))


i, rows = read_star(a.data); name_col = "_rlnTomoName" if "_rlnTomoName" in i else "_rlnMicrographName"
for c in ("_rlnAngleRot", "_rlnAngleTilt", "_rlnAnglePsi"):
    if c not in i: sys.exit(f"{a.data} has no {c}: need refined orientations")
series = a.series or series_with(a.tmproc, a.angpix, a.runs); ref = {}
for r in rows:
    ts = ts_of(r[i[name_col]])
    if ts not in series: continue
    xyz = [float(r[i[f"_rlnCoordinate{q}"]]) * a.data_angpix - (float(r[i[f"_rlnOrigin{q}Angst"]]) if f"_rlnOrigin{q}Angst" in i else 0.0) for q in "XYZ"]
    ref.setdefault(ts, []).append(xyz + [float(r[i[f"_rlnAngle{q}"]]) for q in ("Rot", "Tilt", "Psi")])
if not ref: sys.exit("no refined particles in these series (name mismatch?)")
rng = np.random.default_rng(0)
print(f"{len(ref)} series, {a.angpix:g} A/px; match within {a.match_A:g} A among top {a.n_factor:g} x N peaks; uniform P(<30 deg) = 0.0075")
for run in a.runs:
    d_all, d_shuf, nref = [], [], 0
    for ts in series:
        f = os.path.join(a.tmproc, "matching", f"{ts}_{a.angpix:.2f}Apx_{run}.star")
        if ts not in ref or not os.path.exists(f): continue
        R = np.array(ref[ts]); nref += len(R); j, pr = read_star(f); dims = tomo_dims(a.tmproc, ts, a.angpix)
        P = np.array([[float(x[j[c]]) for c in ("_rlnCoordinateX", "_rlnCoordinateY", "_rlnCoordinateZ", "_rlnAngleRot",
                       "_rlnAngleTilt", "_rlnAnglePsi", "_rlnAutopickFigureOfMerit")] for x in pr])
        P = P[np.argsort(-P[:, 6])][: max(1, int(a.n_factor * len(R)))]; pos = P[:, :3] * dims * a.angpix
        d, k = cKDTree(pos).query(R[:, :3]); ok = d <= a.match_A
        if not ok.any(): continue
        Mr = mats(*R[ok, 3:6].T); Mt = mats(*P[k[ok], 3:6].T)
        d_all.append(ang(Mr, Mt)); d_shuf.append(ang(Mr[rng.permutation(len(Mr))], Mt))
    if not d_all: print(f"  {run}: no matched particles"); continue
    d, s = np.concatenate(d_all), np.concatenate(d_shuf)
    print(f"  {run:14s} matched {len(d)}/{nref}: <30 deg {int((d < 30).sum())}/{len(d)}, >150 deg {int((d > 150).sum())}/{len(d)}, "
          f"median {np.median(d):.0f} deg | shuffled: <30 deg {int((s < 30).sum())}/{len(s)}, >150 deg {int((s > 150).sum())}/{len(s)}")
