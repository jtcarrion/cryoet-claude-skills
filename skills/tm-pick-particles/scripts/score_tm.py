#!/usr/bin/env python3
"""score_tm.py - read a set of Warp TM runs against their controls (tm-pick-particles, gates 4 and 5).

  "$CRYOET_PYTHON" score_tm.py --tmproc <TMPROC> --angpix 10 --runs target target_mirror target_shape target_cyl \
      [--positive ctrl ctrl_mirror --ref published.star --ref-angpix 10] [--exclude ribosomes.star --exclude-angpix 10] \
      [--series ts1 ts2] [--json score.json]

Per run, pooled over series (and per series with --per-series):
  positive runs (--positive, need --ref): for each series the top-N peaks (N = reference particles in that series,
      gold removed) -> precision = fraction within --match-A of a reference particle, recall = fraction of reference
      particles with a peak within --match-A, and the CHANCE precision of N random positions. The control proves the
      set-up (contrast, scale, frame, hand): precision far above chance, and the right hand clearly above the mirror.
  other runs: peaks after removing gold (--gold-A of a > --gold-sd blob) and --exclude sets (--exclude-A; e.g. the
      positive-control hits or known particles of another species); counts above each --thresholds value and the
      mean of the top --top scores. Read target vs its nulls (shape, cyl): a target with no more high peaks than its
      nulls has no specific signal. Thresholds are dataset-specific: calibrate them on the positive control.
Raw counts always printed next to fractions.
"""
import argparse, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tm_common import coords_by_ts, gold_positions, near, series_with, tm_peaks, tomo_dims

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--tmproc", required=True); ap.add_argument("--angpix", type=float, required=True)
ap.add_argument("--runs", nargs="+", required=True); ap.add_argument("--positive", nargs="*", default=[])
ap.add_argument("--ref"); ap.add_argument("--ref-angpix", type=float); ap.add_argument("--match-A", type=float, default=50)
ap.add_argument("--exclude", nargs="*", default=[]); ap.add_argument("--exclude-angpix", type=float, nargs="*", default=[])
ap.add_argument("--exclude-A", type=float, default=120); ap.add_argument("--gold-sd", type=float, default=8)
ap.add_argument("--gold-A", type=float, default=100); ap.add_argument("--no-gold", action="store_true")
ap.add_argument("--series", nargs="*"); ap.add_argument("--thresholds", type=float, nargs="+", default=[2, 3, 4, 5])
ap.add_argument("--top", type=int, default=50); ap.add_argument("--per-series", action="store_true"); ap.add_argument("--json")
a = ap.parse_args()
A = a.angpix
if a.positive and not (a.ref and a.ref_angpix): sys.exit("--positive needs --ref and --ref-angpix")
ref = coords_by_ts(a.ref, a.ref_angpix, A) if a.ref else {}
xa = a.exclude_angpix or [A]
if len(xa) not in (1, len(a.exclude)): sys.exit("--exclude-angpix: give one value for all --exclude files or one per file")
excl = [coords_by_ts(f, xa[k] if len(xa) > 1 else xa[0], A) for k, f in enumerate(a.exclude)]
series = a.series or series_with(a.tmproc, A, a.runs)
rng = np.random.default_rng(0); res = {r: [] for r in a.runs}
for ts in series:
    dims = tomo_dims(a.tmproc, ts, A); gold = np.zeros((0, 3)) if a.no_gold else gold_positions(a.tmproc, ts, A, a.gold_sd)
    ex = [e[ts] for e in excl if ts in e]; ex = np.vstack(ex) if ex else np.zeros((0, 3))
    for run in a.runs:
        p = tm_peaks(a.tmproc, ts, A, run)
        if p is None: continue
        xyz, sc = p; g = near(xyz, gold, a.gold_A / A); row = dict(ts=ts, n=len(sc), gold=int(g.sum()))
        if run in a.positive:
            R = ref.get(ts, np.zeros((0, 3))); N = len(R); top = xyz[~g][:N]
            rnd = rng.uniform([0, 0, 0], dims, (max(N, 1), 3))
            row.update(n_ref=N, tp=int(near(top, R, a.match_A / A).sum()), found=int(near(R, top, a.match_A / A).sum()),
                       chance_tp=int(near(rnd[:N], R, a.match_A / A).sum()), top100=float(sc[~g][:100].mean()))
        else:
            k = ~g & ~near(xyz, ex, a.exclude_A / A); s = sc[k]
            row.update(excluded=int((~g & ~k).sum()), kept=int(k.sum()), top_mean=float(s[: a.top].mean()) if len(s) else float("nan"),
                       **{f">{t:g}": int((s > t).sum()) for t in a.thresholds})
        res[run].append(row)
print(f"{len(series)} series at {A:g} A/px: {' '.join(series[:8])}{' ...' if len(series) > 8 else ''}")
summary = {}
for run, rows in res.items():
    if not rows: print(f"  {run}: no output"); continue
    if run in a.positive:
        n_ref = sum(r["n_ref"] for r in rows); tp = sum(r["tp"] for r in rows); fd = sum(r["found"] for r in rows); ch = sum(r["chance_tp"] for r in rows)
        summary[run] = dict(kind="positive", series=len(rows), n_ref=n_ref, precision=tp / max(n_ref, 1), tp=tp, recall=fd / max(n_ref, 1),
                            found=fd, chance_precision=ch / max(n_ref, 1), top100_mean=float(np.mean([r["top100"] for r in rows])))
        s = summary[run]
        print(f"  {run:24s} POSITIVE top-N: precision {s['precision']:.3f} ({tp}/{n_ref}), recall {s['recall']:.3f} ({fd}/{n_ref}), "
              f"chance {s['chance_precision']:.3f} ({ch}/{n_ref}); top-100 mean {s['top100_mean']:.2f}")
    else:
        summary[run] = dict(kind="search", series=len(rows), peaks=sum(r["n"] for r in rows), gold=sum(r["gold"] for r in rows),
                            excluded=sum(r["excluded"] for r in rows), kept=sum(r["kept"] for r in rows),
                            top_mean=float(np.nanmean([r["top_mean"] for r in rows])),
                            above={f"{t:g}": sum(r[f">{t:g}"] for r in rows) for t in a.thresholds})
        s = summary[run]
        print(f"  {run:24s} peaks {s['peaks']}, gold {s['gold']}, excluded {s['excluded']}, kept {s['kept']}; "
              + ", ".join(f">{k}: {v}" for k, v in s["above"].items()) + f"; top-{a.top} mean {s['top_mean']:.2f}")
    if a.per_series:
        for r in rows: print("      " + "  ".join(f"{k}={v:.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items()))
if a.json: json.dump(dict(series=series, angpix=A, summary=summary, per_series=res), open(a.json, "w"), indent=1)
