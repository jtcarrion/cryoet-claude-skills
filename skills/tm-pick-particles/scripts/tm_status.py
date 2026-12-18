#!/usr/bin/env python3
"""tm_status.py - which TM runs finished for which series (stdlib).  python3 tm_status.py <TMPROC> [--angpix 10]
Per run: series with a STAR, peaks per series (min/median/max), corr volumes present, wall time from the run log."""
import argparse, glob, os, re, statistics
ap = argparse.ArgumentParser(); ap.add_argument("tmproc"); ap.add_argument("--angpix", type=float, default=None); a = ap.parse_args()
M = os.path.join(a.tmproc, "matching"); runs = {}
for f in glob.glob(os.path.join(M, "*Apx_*.star")):
    m = re.match(r"(.+)_(\d+\.\d\d)Apx_(.+)\.star$", os.path.basename(f))
    if not m or (a.angpix and abs(float(m.group(2)) - a.angpix) > 1e-3): continue
    n = sum(1 for l in open(f) if l.strip() and l.split()[0][0].isdigit())
    runs.setdefault((m.group(3), m.group(2)), []).append((m.group(1), n, os.path.exists(f[:-5] + "_corr.mrc")))
tomos = len(glob.glob(os.path.join(a.tmproc, "reconstruction", "*Apx.mrc")))
print(f"{a.tmproc}: {tomos} reconstructions")
for (run, apx), rows in sorted(runs.items()):
    ns = [r[1] for r in rows]; log = os.path.join(a.tmproc, "logs", f"tm_{run}.log")
    print(f"  {run:24s} {apx} A/px  series {len(rows):4d}  peaks min/med/max {min(ns)}/{int(statistics.median(ns))}/{max(ns)}  "
          f"corr {sum(r[2] for r in rows)}/{len(rows)}  log {'yes' if os.path.exists(log) else 'no'}")
if not runs: print("  no TM outputs yet")
