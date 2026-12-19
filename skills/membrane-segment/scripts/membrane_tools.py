#!/usr/bin/env python3
"""Checks and pick selection around membrain-lite output (numpy, scipy, mrcfile; matplotlib for the report picture).

  membrane_tools.py pixels PICKS.star --check                        stop if coordinates look normalized (0-1) or centered
  membrane_tools.py pixels PICKS.star --tomos T1.mrc ... --out P.star   0-1 coordinates (WarpTools TM) -> tomogram pixels
  membrane_tools.py check  DIR                                       per-tomogram mask table, and which pictures to open
  membrane_tools.py report DIR (--tomo T.mrc | --picks-apix A) [--cutoffs 0 50 100 150 200 300]   how many picks lie near a membrane, next to random points
  membrane_tools.py select DIR --picks P.star --out Q.star (--min-dist A | --max-dist A | --label-only)
                                                                     write the picks the user chose; the input is kept

DIR is the --out folder of `membrain-lite segment`. Distances are in A to the nearest mask voxel; 0 = inside the mask."""
import argparse, csv, glob, json, os, re, sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "_lib"))
import starlite  # noqa: E402

XYZ = ["_rlnCoordinateX", "_rlnCoordinateY", "_rlnCoordinateZ"]
DIST = "_rlnMembraneDistanceAngst"
EDGE_A = 100.0          # a mask this close to the side of the volume is often an artifact


def key(name):
    """TS_001 for TS_001.tomostar and TS_001_10.00Apx.mrc (same rule as membrain-lite)"""
    return re.sub(r"(_\d+(\.\d+)?Apx)?(\.(tomostar|mrcs?|rec|st|star))?$", "", os.path.basename(name), flags=re.I)


def star_picks(path):
    blocks = starlite.read(path)
    b = next((b for b in blocks.values() if b.loop and XYZ[0] in b.cols), None)
    if b is None:
        hint = ": it holds centered coordinates; convert them to pixels from the corner first" if any(
            c.startswith("_rlnCenteredCoordinate") for q in blocks.values() for c in q.cols) else ""
        sys.exit("%s has no %s column%s" % (path, XYZ[0], hint))
    n = next((c for c in ("_rlnTomoName", "_rlnMicrographName") if c in b.cols), None)
    return blocks, b, (np.array([key(v) for v in b.values(n)]) if n else None), np.array([b.floats(c) for c in XYZ]).T


def mask_files(d):
    f = sorted(p for p in glob.glob(os.path.join(d, "*_membrane.mrc")))
    if not f:
        sys.exit("no *_membrane.mrc in %s" % d)
    return [(os.path.basename(p)[:-len("_membrane.mrc")], p) for p in f]


def load(path):
    import mrcfile
    with mrcfile.open(path, permissive=True) as m:
        return np.asarray(m.data) > 0, float(m.voxel_size.x)


def cmd_pixels(a):
    if not a.picks.endswith(".star"):
        if a.check:
            return
        sys.exit("only a STAR file can be converted")
    blocks, b, names, xyz = star_picks(a.picks)
    norm = len(xyz) > 0 and xyz.max() <= 1.0 and xyz.min() >= 0
    if a.check:
        if norm:
            sys.exit("ERROR: coordinates in %s are all between 0 and 1: normalized (WarpTools template matching). "
                     "Set NORMALIZED=1" % a.picks)
        if len(xyz) and (xyz < 0).mean() > .2:
            sys.exit("ERROR: %d of %d picks in %s have a negative coordinate: centered, not counted from the corner"
                     % ((xyz < 0).any(1).sum(), len(xyz), a.picks))
        return
    if not (a.tomos and a.out):
        sys.exit("give --tomos and --out")
    if not norm:
        sys.exit("ERROR: %s does not look normalized (largest value %g): leave NORMALIZED out" % (a.picks, xyz.max()))
    if names is None:
        sys.exit("ERROR: no tomogram name column")
    import mrcfile
    dims = {}
    for t in a.tomos:
        with mrcfile.mmap(t, permissive=True, mode="r") as m:
            dims[key(t)] = m.data.shape[::-1]
    hit = np.array([n in dims for n in names])
    b.rows = [r for r, h in zip(b.rows, hit) if h]
    new = np.array([x * np.array(dims[n]) for x, n in zip(xyz[hit], names[hit])]).reshape(-1, 3)
    for i, c in enumerate(XYZ):
        b.set_values(c, ["%.4f" % v for v in new[:, i]])
    starlite.write(a.out, blocks)
    print("%d of %d picks converted from 0-1 to tomogram pixels -> %s" % (hit.sum(), len(hit), a.out))


def cmd_check(a):
    rows = []
    for stem, p in mask_files(a.dir):
        m, vox = load(p)
        n = int(m.sum()); e = max(1, int(round(EDGE_A / vox)))
        inner = m[:, e:-e, e:-e].sum()
        rows.append((stem, 100.0 * n / m.size, 100.0 * (n - inner) / n if n else 0.0))
    pc = np.array([r[1] for r in rows])
    print("%d masks | percent of the volume marked: min %.2f, median %.2f, max %.2f" % (len(rows), pc.min(), np.median(pc), pc.max()))
    empty = [r[0] for r in rows if r[1] == 0]
    if empty:
        print("EMPTY masks (%d): %s" % (len(empty), " ".join(empty[:10])))
    side = [r for r in rows if r[2] > 30]
    if side:
        print("more than 30%% of the mask within %d A of the side of the volume (often an artifact), %d tomograms: %s"
              % (EDGE_A, len(side), " ".join("%s(%.0f%%)" % (r[0], r[2]) for r in sorted(side, key=lambda r: -r[2])[:8])))
    order = np.argsort(pc)
    look = []
    for lab, i in (("least membrane", order[0]), ("typical", order[len(order) // 2]), ("most membrane", order[-1])):
        if rows[i][0] not in [q[1] for q in look]:
            look.append((lab, rows[i][0], pc[i]))
    print("LOOK AT THESE before trusting any mask:")
    for lab, s, q in look:
        print("  %-15s %5.2f%%  %s" % (lab, q, os.path.join(a.dir, s + "_membrane.png")))


def distances(d):
    out = {}
    for p in sorted(glob.glob(os.path.join(d, "*_pick_distances.csv"))):
        stem = os.path.basename(p)[:-len("_pick_distances.csv")]
        if stem == "all":
            continue
        with open(p) as fh:
            out[stem] = np.array([[float(r[c]) for c in ("x", "y", "z", "membrane_distance_A")] for r in csv.DictReader(fh)]).reshape(-1, 4)
    if not out:
        sys.exit("no *_pick_distances.csv in %s: run the segmentation again with PICKS" % d)
    return out


def tomo_apix(path):
    import mrcfile
    with mrcfile.mmap(path, permissive=True, mode="r") as m:
        v = float(m.voxel_size.x)
    return v if v > 0 else sys.exit("%s has no pixel size in its header: give --picks-apix" % path)


def cmd_report(a):
    from scipy.spatial import cKDTree
    apix = a.picks_apix or tomo_apix(a.tomo)
    D = distances(a.dir); rng = np.random.default_rng(0); masks = dict(mask_files(a.dir)); R = []; used = []
    for stem, q in D.items():
        if stem not in masks or not len(q):
            continue
        m, vox = load(masks[stem]); used.append(q[:, 3])
        # random points over x and y, at the heights of the picks: the chance level for "near a membrane"
        lo, hi = np.clip((np.percentile(q[:, 2], [2, 98]) + .5) * apix / vox, 0, m.shape[0])
        n = min(a.random, 20 * len(q)); r = rng.random((n, 3)) * [max(hi - lo, 1), m.shape[1], m.shape[2]] + [lo, 0, 0]
        R.append(np.full(n, np.inf) if not m.any() else
                 cKDTree(np.argwhere(m), compact_nodes=False, balanced_tree=False).query(np.floor(r))[0] * vox)
    d = np.concatenate(used); w = np.concatenate([np.full(len(r), len(q) / float(len(r))) for r, q in zip(R, used)]); r = np.concatenate(R)
    print("%d picks in %d tomograms | median distance to a membrane %.0f A" % (len(d), len(used), np.median(d)))
    print("%10s %22s %20s" % ("within (A)", "picks", "random points"))
    tab = []
    for c in a.cutoffs:
        k = int((d <= c).sum()); f = float(w[r <= c].sum() / w.sum())
        tab.append(dict(within_A=c, picks=k, of=len(d), percent=round(100.0 * k / len(d), 1), random_percent=round(100 * f, 1)))
        print("%10g %10d (%5.1f%%) %18.1f%%" % (c, k, 100.0 * k / len(d), 100 * f))
    print("More picks than random near a membrane can be false picks ON membranes or real membrane-bound particles: look "
          "before removing any. Distances are to the mask edge, +-20 A.")
    if (~np.isfinite(d)).any():
        print("note: %d picks are in tomograms with an empty mask (distance inf)" % (~np.isfinite(d)).sum())
    with open(os.path.join(a.dir, "distance_report.json"), "w") as fh:
        json.dump(dict(picks=len(d), tomograms=len(used), table=tab), fh, indent=1)
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    except ImportError:
        print("no matplotlib: no picture"); return
    b = np.arange(0, 1001, 25); fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(d, b, weights=np.full(len(d), 100.0 / len(d)), color="#0072B2", label="picks (%d)" % len(d))
    ax.hist(r, b, weights=100 * w / w.sum(), histtype="step", lw=2, color="#D55E00", label="random points")
    ax.set_xlabel("distance to the nearest membrane mask (Å)"); ax.set_ylabel("percent per 25 Å"); ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(os.path.join(a.dir, "distance_report.png"), dpi=130)


def cmd_select(a):
    if sum((a.min_dist is not None, a.max_dist is not None, a.label_only)) < 1:
        sys.exit("choose --min-dist A, --max-dist A (or both), or --label-only")
    if os.path.abspath(a.out) == os.path.abspath(a.picks):
        sys.exit("--out must be a new file")
    blocks, b, names, xyz = star_picks(a.picks); D = {key(s): q for s, q in distances(a.dir).items()}
    if names is None:
        if len(D) != 1:
            sys.exit("the STAR has no tomogram name column")
        names = np.array(list(D) * len(xyz))
    dist = np.full(len(xyz), np.nan)
    for t in sorted(set(names)):
        i = np.where(names == t)[0]
        if t not in D:
            continue
        if len(D[t]) != len(i) or np.abs(D[t][:, :3] - xyz[i]).max() > .01:
            sys.exit("%s: the distance file was made from other picks; run the segmentation again with PICKS=%s" % (t, a.picks))
        dist[i] = D[t][:, 3]
    none = np.isnan(dist); keep = ~none
    if none.any():
        print("WARNING: %d picks have no distance (their tomogram was not segmented); %s" % (none.sum(), "left unlabeled" if a.label_only else "they are NOT in the output"))
    if a.label_only:
        keep[:] = True
    else:
        if a.min_dist is not None: keep &= np.nan_to_num(dist, nan=-1) >= a.min_dist
        if a.max_dist is not None: keep &= np.nan_to_num(dist, nan=np.inf) <= a.max_dist
    b.set_values(DIST, ["%.1f" % v if np.isfinite(v) else "99999.0" if v == np.inf else "-1.0" for v in dist])
    b.rows = [r for r, k in zip(b.rows, keep) if k]
    starlite.write(a.out, blocks)
    print("kept %d of %d picks (%d removed) -> %s | column %s added" % (keep.sum(), len(keep), (~keep).sum(), a.out, DIST))


def main():
    P = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    S = P.add_subparsers(dest="cmd"); S.required = True
    s = S.add_parser("pixels"); s.add_argument("picks"); s.add_argument("--check", action="store_true"); s.add_argument("--tomos", nargs="+"); s.add_argument("--out"); s.set_defaults(f=cmd_pixels)
    s = S.add_parser("check"); s.add_argument("dir"); s.set_defaults(f=cmd_check)
    s = S.add_parser("report"); s.add_argument("dir"); s.add_argument("--cutoffs", nargs="+", type=float, default=[0, 50, 100, 150, 200, 300]); s.add_argument("--random", type=int, default=5000); g = s.add_mutually_exclusive_group(required=True); g.add_argument("--picks-apix", type=float, help="pixel size of the pick coordinates"); g.add_argument("--tomo", help="a tomogram whose pixels the picks are in (its header gives the size)"); s.set_defaults(f=cmd_report)
    s = S.add_parser("select"); s.add_argument("dir"); s.add_argument("--picks", required=True); s.add_argument("--out", required=True); s.add_argument("--min-dist", type=float); s.add_argument("--max-dist", type=float); s.add_argument("--label-only", action="store_true"); s.set_defaults(f=cmd_select)
    a = P.parse_args(); a.f(a)


if __name__ == "__main__":
    main()
