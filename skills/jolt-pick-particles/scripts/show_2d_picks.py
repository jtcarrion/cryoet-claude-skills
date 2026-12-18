#!/usr/bin/env python3
"""Look at 2D picks before spending GPU time on JOLT: picks on the lowest tilt and on a high tilt, next to the SAME picks
shifted by two particle diameters (the null). Good picks sit on particles; the shifted ones should look clearly worse.
Also prints picks per tilt. A full pick budget is NOT evidence of quality: noise fills it too. Picks in the gaps between
particles mean inverted contrast (dogpick --bright); picks on black dots are gold beads.

  show_2d_picks.py --stack TS.st --tlt TS.tlt --picks TS_picks.star --diameter-A 250 --out TS_picks.png [--apix 10]
The images are band-passed for display only. Needs numpy, scipy, mrcfile and matplotlib ($CRYOET_PYTHON).
"""
import argparse, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "_lib"))


def read_picks(path):
    cols, rows = [], []
    with open(path) as fh:
        for ln in fh:
            s = ln.strip()
            if s.startswith("_"):
                cols.append(s.split()[0].lstrip("_"))
            elif s and cols and not s.startswith(("#", "data_", "loop_")):
                rows.append(s.split())
    need = ["rlnMicrographName", "rlnCoordinateX", "rlnCoordinateY"]
    if any(c not in cols for c in need):
        raise SystemExit("%s has no %s" % (path, need))
    i = [cols.index(c) for c in need]
    if "rlnAutopickFigureOfMerit" in cols:   # best first
        k = cols.index("rlnAutopickFigureOfMerit")
        rows.sort(key=lambda r: -float(r[k]))
    return [(r[i[0]], float(r[i[1]]), float(r[i[2]])) for r in rows]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stack", required=True)
    ap.add_argument("--tlt", required=True, help="tilt angles, one per section")
    ap.add_argument("--picks", required=True, help="<TS>_picks.star from dogpick or jolt detect_2d")
    ap.add_argument("--diameter-A", type=float, required=True)
    ap.add_argument("--apix", type=float, help="default: MRC header")
    ap.add_argument("--high", type=float, default=45.0, help="high tilt to show (default 45 degrees)")
    ap.add_argument("--max-picks", type=int, default=150, help="best-scored picks drawn per tilt (default 150)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import numpy as np
    import mrcfile
    from scipy.ndimage import gaussian_filter
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    tilts = [float(x.split()[0]) for x in open(a.tlt) if x.strip()]
    per = {}
    for name, x, y in read_picks(a.picks):
        m = re.search(r"(\d+)(?:\.[A-Za-z]+)?$", name)
        if not m:
            raise SystemExit("cannot read a tilt number from %r" % name)
        per.setdefault(int(m.group(1)) - 1, []).append((x, y))
    n = [len(per.get(i, [])) for i in range(len(tilts))]
    print("picks per tilt: min %d, median %d, max %d; tilts without picks: %d of %d" % (
        min(n), int(np.median(n)), max(n), n.count(0), len(n)))
    with mrcfile.mmap(a.stack, permissive=True, mode="r") as m:
        if m.data.shape[0] != len(tilts):
            raise SystemExit("%d sections but %d tilt angles" % (m.data.shape[0], len(tilts)))
        apix = a.apix or float(m.voxel_size.x)
        if not 0.3 < apix < 100 or apix == 1.0:
            raise SystemExit("pixel size %g in the header looks wrong: give --apix" % apix)
        low = int(np.argmin(np.abs(np.array(tilts))))
        high = int(np.argmin(np.abs(np.abs(np.array(tilts)) - a.high)))
        imgs = {i: np.array(m.data[i], dtype=np.float32) for i in (low, high)}
    d = a.diameter_A / apix
    plt.style.use("dark_background")
    fig, ax = plt.subplots(2, 2, figsize=(14, 14), constrained_layout=True)
    for r, i in enumerate((low, high)):
        im = gaussian_filter(imgs[i], 0.12 * d) - gaussian_filter(imgs[i], 1.5 * d)   # band-pass: raw tilts are too noisy to judge
        lo, hi = np.percentile(im, (1, 99))
        p = np.array(per.get(i, [])[:a.max_picks] or np.zeros((0, 2)))
        for c, (sh, label, col) in enumerate(((0, "picks", "#56B4E9"), (2 * d, "null: same picks shifted", "#E69F00"))):
            q = np.column_stack(((p[:, 0] + sh) % im.shape[1], (p[:, 1] + sh) % im.shape[0]))
            ax[r, c].imshow(im, cmap="gray", vmin=lo, vmax=hi, origin="lower")
            for x, y in q:
                ax[r, c].add_patch(plt.Circle((x, y), d / 2, fill=False, ec=col, lw=0.8))
            ax[r, c].set_title("%.0f deg: %s (%d drawn of %d)" % (tilts[i], label, len(q), n[i]))
            ax[r, c].axis("off")
    fig.savefig(a.out, dpi=110)
    print("wrote %s: compare left (picks) with right (shifted null)" % a.out)


if __name__ == "__main__":
    main()
