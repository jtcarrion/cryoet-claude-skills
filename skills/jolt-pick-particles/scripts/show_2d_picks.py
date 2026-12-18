#!/usr/bin/env python3
"""Look at 2D picks before spending GPU time on JOLT: picks on the lowest tilt and on a high tilt, next to the SAME picks
shifted by two particle diameters (the null). Good picks sit on particles; the shifted ones should look clearly worse.
Also prints picks per tilt. A full pick budget is NOT evidence of quality: noise fills it too. Picks in the gaps between
particles mean inverted contrast (dogpick --bright); picks on black dots are gold beads.
In crowded cells the two can look alike by eye, so for each tilt shown it also prints a measurement over ALL picks: how much
darker the image is at the picks than at shifted copies (in spreads of those copies; near 0 = no better than chance, negative =
picks on bright spots), and how far the darkest point of the averaged pick lies from its center (should be near 0).
--check-labels turns this into a gate for training labels: exit 0 = OK, 3 = do not train (wrong frame, offset or no signal),
4 = cannot tell (too few labels). A wrong tomogram frame looks perfect at 0 degrees and only shows at a high tilt.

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


def measure(im, pts, d):
    """(contrast vs shifted copies in SDs, offset in px of the darkest point of the average pick); None if too few picks."""
    import numpy as np
    lo, hi = np.percentile(im, (1, 99))
    im = np.clip(im, lo, hi)                       # gold beads must not decide
    h = int(round(0.75 * d))
    p = np.rint(np.asarray(pts, dtype=float).reshape(-1, 2)).astype(int)
    def mean_at(dx, dy):
        x, y = p[:, 0] + dx, p[:, 1] + dy
        ok = (x >= 0) & (y >= 0) & (x < im.shape[1]) & (y < im.shape[0])
        return im[y[ok], x[ok]].mean() if ok.sum() >= 20 else np.nan
    null = [mean_at(int(round(r * d * np.cos(t))), int(round(r * d * np.sin(t))))
            for r in (1.5, 2, 2.5, 3) for t in np.arange(12) * np.pi / 6]
    null = np.array([v for v in null if np.isfinite(v)])
    c = mean_at(0, 0)
    if len(null) < 10 or not np.isfinite(c) or null.std() == 0:
        return None
    avg = np.array([[mean_at(dx, dy) for dx in range(-h, h + 1)] for dy in range(-h, h + 1)])
    k = np.unravel_index(np.nanargmin(avg), avg.shape)
    return (null.mean() - c) / null.std(), float(np.hypot(k[0] - h, k[1] - h))


def judge(res, span, d):
    """Verdict on training labels from the low- and high-tilt measurements. The cutoffs are working values from one dataset."""
    if span < 20:
        return 4, "the two tilts are less than 20 degrees apart; a wrong frame would not show"
    if None in res:
        return 4, "too few labels on one of the tilts to measure; inspect the picture with the user"
    (c0, o0), (c1, o1) = res
    if c0 < 3:
        return 3, "no clear signal at the lowest tilt: wrong pixel size, origin or series, or a particle too small to see"
    if o0 > 0.2 * d:
        return 3, "labels are off-center at the lowest tilt: wrong origin or pixel size"
    if c1 < 0.5 * c0 or o1 > 0.2 * d:
        return 3, "good at the lowest tilt but not at the high tilt: wrong frame (try the other LABELS_FRAME), mirrored z, or another alignment"
    return 0, "labels sit on density at both tilts"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stack", required=True)
    ap.add_argument("--tlt", required=True, help="tilt angles, one per section")
    ap.add_argument("--picks", required=True, help="<TS>_picks.star from dogpick or jolt detect_2d")
    ap.add_argument("--diameter-A", type=float, required=True)
    ap.add_argument("--apix", type=float, help="default: MRC header")
    ap.add_argument("--high", type=float, default=45.0, help="high tilt to show (default 45 degrees)")
    ap.add_argument("--max-picks", type=int, default=150, help="best-scored picks drawn per tilt (default 150)")
    ap.add_argument("--check-labels", action="store_true", help="judge training labels; exit 3 = do not train, 4 = cannot tell")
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
    res = []
    for r, i in enumerate((low, high)):
        im = gaussian_filter(imgs[i], 0.12 * d) - gaussian_filter(imgs[i], 1.5 * d)   # band-pass: raw tilts are too noisy to judge
        lo, hi = np.percentile(im, (1, 99))
        got = measure(im, per.get(i, []), d)
        res.append(got)
        print("%5.0f deg: " % tilts[i] + ("too few picks to measure" if got is None else
              "picks darker than shifted copies by %.1f SD; darkest point %.0f px (%.0f A) from the pick center"
              % (got[0], got[1], got[1] * apix)))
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
    if a.check_labels:
        code, why = judge(res, abs(tilts[high] - tilts[low]), d)
        print("LABEL CHECK: %s - %s" % ({0: "OK", 3: "STOP, do not train", 4: "CANNOT TELL"}[code], why))
        sys.exit(code)


if __name__ == "__main__":
    main()
