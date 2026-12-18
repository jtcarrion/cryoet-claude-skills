#!/usr/bin/env python3
"""score_tm.py - read a set of Warp TM runs against their controls (tm-pick-particles, gates 5 and 6).

  "$CRYOET_PYTHON" score_tm.py --tmproc <TMPROC> --angpix 10 --runs ctrl ctrl_mirror target target_shape target_cyl \
      [--positive ctrl ctrl_mirror --ref known.star --ref-angpix 10 [--incomplete-ref]] \
      [--mask '<dir>/{ts}.mrc' [--mask-flip-z] [--restrict-mask]] [--exclude other.star --exclude-angpix 10] \
      [--series ts1 ts2] [--json score.json]

Positive runs (--positive; need --ref = known positions of THAT species in these tomograms):
  recall of the reference within --match-A as a function of the number of peaks taken (per series: 0.5, 1, 2, 4, 8 x
  the reference count, gold removed, inside the mask with --restrict-mask), next to two chance levels:
    shifted  the reference itself moved by --shift-A in a random direction (keeps crowding and compartments)
    random   uniform positions (inside the mask with --restrict-mask)
  and precision of the top-N (N = reference count). With --incomplete-ref (the reference lists only part of the
  particles, e.g. a published subset) precision is a LOWER BOUND and recall is the number to read.
  The run that is also the target (reference = target species): recall is optimistic if the template was averaged
  from those same particles or the reference came from template matching - say so.
Search runs (all others): peaks after removing gold (--gold-A of a > --gold-sd blob; --no-gold) and --exclude sets;
  counts above each --thresholds value and top-K mean. Compare target vs its nulls (shape, cyl).
Mask (--mask, a compartment the target must be in, e.g. a nucleus mask; any grid with the same physical extent;
  --mask-flip-z if it is Z-mirrored relative to the tomograms): every run reports, per score threshold, peaks inside
  and OUTSIDE the mask - outside peaks are certain false positives - and the fraction inside next to the mask's volume
  fraction (no enrichment = the template does not prefer the compartment).
Packing: the reference's nearest-neighbour distances are printed (set --peak_distance below the 5th percentile).
Raw counts always printed next to fractions. Thresholds are dataset-specific: calibrate on the positive control.
"""
import argparse, json, os, sys
import numpy as np
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tm_common import RegionMask, coords_by_ts, gold_positions, near, series_with, shifted, tm_peaks, tomo_dims

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--tmproc", required=True); ap.add_argument("--angpix", type=float, required=True)
ap.add_argument("--runs", nargs="+", required=True); ap.add_argument("--positive", nargs="*", default=[])
ap.add_argument("--ref"); ap.add_argument("--ref-angpix", type=float); ap.add_argument("--match-A", type=float, default=50)
ap.add_argument("--incomplete-ref", action="store_true", help="reference lists only part of the particles")
ap.add_argument("--shift-A", type=float, default=150, help="shift of the shifted-reference chance level (A)")
ap.add_argument("--n-factors", type=float, nargs="+", default=[0.5, 1, 2, 4, 8], help="peaks taken = factor x ref count")
ap.add_argument("--mask", help="compartment mask path with {ts}"); ap.add_argument("--mask-flip-z", action="store_true")
ap.add_argument("--restrict-mask", action="store_true", help="score only peaks (and random positions) inside the mask")
ap.add_argument("--exclude", nargs="*", default=[]); ap.add_argument("--exclude-angpix", type=float, nargs="*", default=[])
ap.add_argument("--exclude-A", type=float, default=120); ap.add_argument("--gold-sd", type=float, default=8)
ap.add_argument("--gold-A", type=float, default=100); ap.add_argument("--no-gold", action="store_true")
ap.add_argument("--series", nargs="*"); ap.add_argument("--thresholds", type=float, nargs="+", default=[2, 3, 4, 5])
ap.add_argument("--top", type=int, default=50); ap.add_argument("--per-series", action="store_true"); ap.add_argument("--json")
a = ap.parse_args()
A = a.angpix
if a.positive and not (a.ref and a.ref_angpix): sys.exit("--positive needs --ref and --ref-angpix")
if a.restrict_mask and not a.mask: sys.exit("--restrict-mask needs --mask")
ref = coords_by_ts(a.ref, a.ref_angpix, A) if a.ref else {}
xa = a.exclude_angpix or [A]
if len(xa) not in (1, len(a.exclude)): sys.exit("--exclude-angpix: give one value for all --exclude files or one per file")
excl = [coords_by_ts(f, xa[k] if len(xa) > 1 else xa[0], A) for k, f in enumerate(a.exclude)]
mask = RegionMask(a.mask, a.mask_flip_z) if a.mask else None
series = a.series or series_with(a.tmproc, A, a.runs)
if a.ref:
    miss = [s for s in series if s not in ref]
    if miss: print(f"WARNING: {len(miss)} series have no reference particles (name mismatch?): {miss[:3]}")
rng = np.random.default_rng(0); res = {r: [] for r in a.runs}; info = {}
for ts in series:
    dims = tomo_dims(a.tmproc, ts, A); gold = np.zeros((0, 3)) if a.no_gold else gold_positions(a.tmproc, ts, A, a.gold_sd)
    ex = [e[ts] for e in excl if ts in e]; ex = np.vstack(ex) if ex else np.zeros((0, 3))
    R = ref.get(ts, np.zeros((0, 3))); N = len(R)
    inR = mask.inside(ts, R, A, dims) if (mask and N) else None
    info[ts] = dict(n_ref=N, gold=len(gold), mask_fraction=mask.fraction(ts) if mask else None,
                    ref_inside_mask=int(inR.sum()) if inR is not None else None)
    if N > 1:
        nn = cKDTree(R).query(R, k=2)[0][:, 1] * A; info[ts]["ref_nn_A_p5_p50"] = [float(np.percentile(nn, 5)), float(np.median(nn))]
    rnd = rng.uniform([0, 0, 0], dims, (20000, 3))
    if a.restrict_mask:
        ins = mask.inside(ts, rnd, A, dims)
        if ins is not None: rnd = rnd[ins]
    for run in a.runs:
        p = tm_peaks(a.tmproc, ts, A, run)
        if p is None: continue
        xyz, sc = p; g = near(xyz, gold, a.gold_A / A); row = dict(ts=ts, n=len(sc), gold=int(g.sum()))
        ins = mask.inside(ts, xyz, A, dims) if mask else None
        keep = ~g & (ins if (a.restrict_mask and ins is not None) else True)
        if ins is not None:
            row["inside"] = {f"{t:g}": int((~g & ins & (sc > t)).sum()) for t in a.thresholds}
            row["outside"] = {f"{t:g}": int((~g & ~ins & (sc > t)).sum()) for t in a.thresholds}
            row["inside_top500"] = float(ins[~g][:500].mean()) if (~g).any() else float("nan")
        if run in a.positive:
            top_all = xyz[keep]; row.update(n_ref=N)
            if N:
                Rs = shifted(R, dims, a.shift_A, A, rng)
                for f in a.n_factors:
                    k = max(1, int(round(f * N))); top = top_all[:k]; rr = rnd[rng.permutation(len(rnd))[:k]]
                    row[f"recall@{f:g}N"] = int(near(R, top, a.match_A / A).sum())
                    row[f"shifted@{f:g}N"] = int(near(Rs, top, a.match_A / A).sum())
                    row[f"random@{f:g}N"] = int(near(R, rr, a.match_A / A).sum())
                row["tp_topN"] = int(near(top_all[:N], R, a.match_A / A).sum())
            row["top100"] = float(sc[keep][:100].mean()) if keep.any() else float("nan")
        else:
            k = keep & ~near(xyz, ex, a.exclude_A / A); s = sc[k]
            row.update(excluded=int((keep & ~k).sum()), kept=int(k.sum()), top_mean=float(s[: a.top].mean()) if len(s) else float("nan"),
                       **{f">{t:g}": int((s > t).sum()) for t in a.thresholds})
        res[run].append(row)

nref = sum(v["n_ref"] for v in info.values())
print(f"{len(series)} series at {A:g} A/px; reference particles {nref}" + (" (INCOMPLETE: precision is a lower bound)" if a.incomplete_ref else ""))
nn = [v["ref_nn_A_p5_p50"] for v in info.values() if "ref_nn_A_p5_p50" in v]
if nn: print(f"reference nearest-neighbour distance: p5 {np.mean([x[0] for x in nn]):.0f} A, median {np.mean([x[1] for x in nn]):.0f} A -> keep --peak_distance below the p5")
if mask:
    fr = [v["mask_fraction"] for v in info.values() if v["mask_fraction"] is not None]
    ri = sum(v["ref_inside_mask"] or 0 for v in info.values())
    print(f"mask: {len(fr)}/{len(series)} series have one; volume fraction {np.mean(fr) if fr else float('nan'):.3f}; reference inside {ri}/{nref}"
          + ("  <- low: wrong frame? try --mask-flip-z" if nref and ri < 0.7 * nref else ""))
summary = {}
for run, rows in res.items():
    if not rows: print(f"  {run}: no output"); continue
    s = dict(series=len(rows), peaks=sum(r["n"] for r in rows), gold=sum(r["gold"] for r in rows))
    if run in a.positive:
        n_ref = sum(r["n_ref"] for r in rows); s.update(kind="positive", n_ref=n_ref)
        line = f"  {run:22s} POSITIVE recall of {n_ref} within {a.match_A:g} A:"
        for f in a.n_factors:
            rc, sh, rd = (sum(r.get(f"{k}@{f:g}N", 0) for r in rows) for k in ("recall", "shifted", "random"))
            s[f"{f:g}N"] = dict(recall=rc, shifted=sh, random=rd)
            line += f"\n      top {f:g}xN: {rc}/{n_ref} ({rc / max(n_ref, 1):.3f})   shifted-ref chance {sh}/{n_ref}   random {rd}/{n_ref}"
        tp = sum(r.get("tp_topN", 0) for r in rows); s["precision_topN"] = tp / max(n_ref, 1)
        line += f"\n      precision of top N: {tp}/{n_ref} ({s['precision_topN']:.3f}){' - lower bound (incomplete reference)' if a.incomplete_ref else ''}"
        print(line)
    else:
        s.update(kind="search", excluded=sum(r["excluded"] for r in rows), kept=sum(r["kept"] for r in rows),
                 top_mean=float(np.nanmean([r["top_mean"] for r in rows])), above={f"{t:g}": sum(r[f">{t:g}"] for r in rows) for t in a.thresholds})
        print(f"  {run:22s} peaks {s['peaks']}, gold {s['gold']}, excluded {s['excluded']}, kept {s['kept']}; "
              + ", ".join(f">{k}: {v}" for k, v in s["above"].items()) + f"; top-{a.top} mean {s['top_mean']:.2f}")
    if mask and any("inside" in r for r in rows):
        s["inside"] = {k: sum(r.get("inside", {}).get(k, 0) for r in rows) for k in (f"{t:g}" for t in a.thresholds)}
        s["outside"] = {k: sum(r.get("outside", {}).get(k, 0) for r in rows) for k in (f"{t:g}" for t in a.thresholds)}
        s["inside_top500"] = float(np.nanmean([r["inside_top500"] for r in rows if "inside_top500" in r]))
        print("      mask in/out (out = certain false positives): " + ", ".join(f">{k}: {s['inside'][k]}/{s['outside'][k]}" for k in s["inside"])
              + f"; top-500 inside {s['inside_top500']:.2f}")
    summary[run] = s
    if a.per_series:
        for r in rows: print("      " + "  ".join(f"{k}={v:.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items()))
if a.json: json.dump(dict(series=series, angpix=A, info=info, summary=summary, per_series=res), open(a.json, "w"), indent=1)
