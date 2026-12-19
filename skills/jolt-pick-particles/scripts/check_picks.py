#!/usr/bin/env python3
"""check_picks.py -- sanity/QC of 3D particle picks on the tomograms they will be exported from (numpy + mrcfile, 3.8+).

1. Frame test (needs --tomo-dir): local density contrast at the picks, at random positions, and at the picks
   mirrored in Z, in Y and in both. Picks in the right frame sit on density: their contrast is clearly darker than
   random AND darker than every mirrored copy. If a mirrored copy wins, the picks are in a mirrored frame (e.g. an
   old JOLT output, or --output_frame teamtomo used on Warp tomograms). Nothing wins -> weak picks, wrong tomogram
   or wrong pixel size.
2. Reference test (needs --ref): recall / precision within 50 and 100 A against a reference coordinate set, with RAW
   counts (matched / labeled, picks) and a shifted-position control (the same picks moved by --shift-A in x and y,
   wrapped inside the tomogram) so "beyond chance" can be stated.
3. Optional contrast filter (--write OUT --max-cz Z): writes the picks whose contrast z-score (vs random positions in
   the same tomogram) is <= Z, optionally dropping gold-like points (--drop-gold).

    check_picks.py --star <jproj>/joint_optimize/*/*_particles.star --coords-angpix 10 \
        --tomo-dir <warp>/warp_tiltseries/reconstruction [--tomo-pattern '{ts}_*.mrc'] [--diameter-A 250] \
        [--ref ref.star --ref-angpix 10] [--write picks_cz-2.star --max-cz -2 --drop-gold] [--json out.json]

Contrast = (mean in a core sphere - mean in a shell) / std of the shell; core radius 0.4 D, shell 0.6-0.9 D for
particle diameter D. Protein is dark in Warp/IMOD tomograms (default); --protein-bright flips the sign. Tilt series
are matched by rlnMicrographName / rlnTomoName with directory, extension (.tomostar/.mrc) and a trailing
_<angpix>Apx removed. Coordinates: rlnCoordinateX/Y/Z * pixel size - rlnOrigin*Angst, or rlnCenteredCoordinate*Angst
(+ half the tomogram size). Reads only small sub-volumes (memory-mapped). Read-only unless --write/--json.
Exit 0 = frame OK (or no frame test), 1 = mirrored or inconclusive, 2 = input error.
"""
import argparse
import glob
import json
import math
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "_lib"))
import starlite  # noqa: E402

ARMS = ("as_is", "mirror_z", "mirror_y", "mirror_yz")


def ts_key(name):
    b = os.path.basename(str(name))
    b = re.sub(r"\.(tomostar|mrc|rec|st|star)$", "", b)
    return re.sub(r"_\d+(\.\d+)?Apx$", "", b)


def read_points(paths, angpix, need_tomo_dims=None):
    """-> {ts: dict(xyz_A=(n,3) or None, centered=(n,3) or None, rows=[(file_idx,row_idx)])}, blocks per file."""
    out, files = {}, []
    for fi, p in enumerate(paths):
        blocks = starlite.read(p)
        b = starlite.particles(blocks)
        files.append((p, blocks, b))
        cols = b.cols
        name_col = next((c for c in ("_rlnTomoName", "_rlnMicrographName") if c in cols), None)
        if name_col is None:
            raise SystemExit("%s: no _rlnTomoName / _rlnMicrographName column" % p)
        names = [ts_key(v) for v in b.values(name_col)]
        if "_rlnCoordinateX" in cols:
            if angpix is None:
                raise SystemExit("%s has rlnCoordinateX/Y/Z: give its pixel size" % p)
            xyz = np.array([b.floats("_rlnCoordinate" + a) for a in "XYZ"]).T * angpix
            if "_rlnOriginXAngst" in cols:
                xyz -= np.array([b.floats("_rlnOrigin%sAngst" % a) for a in "XYZ"]).T
            centered = False
        elif "_rlnCenteredCoordinateXAngst" in cols:
            xyz = np.array([b.floats("_rlnCenteredCoordinate%sAngst" % a) for a in "XYZ"]).T
            if "_rlnOriginXAngst" in cols:
                xyz -= np.array([b.floats("_rlnOrigin%sAngst" % a) for a in "XYZ"]).T
            centered = True
        else:
            raise SystemExit("%s: no coordinate columns" % p)
        for i, n in enumerate(names):
            d = out.setdefault(n, {"xyz": [], "centered": centered, "rows": []})
            if d["centered"] != centered:
                raise SystemExit("series %s mixes centered and corner coordinates" % n)
            d["xyz"].append(xyz[i])
            d["rows"].append((fi, i))
    for d in out.values():
        d["xyz"] = np.array(d["xyz"], dtype=float).reshape(-1, 3)
    return out, files


class Tomo:
    def __init__(self, path, angpix=None, bright=False):
        import mrcfile
        self.m = mrcfile.mmap(path, mode="r", permissive=True)
        self.v = self.m.data  # (nz, ny, nx)
        self.nz, self.ny, self.nx = self.v.shape
        a = float(self.m.voxel_size.x)
        self.apix = angpix if angpix else a
        if not self.apix or self.apix <= 0 or (not angpix and abs(a - 1.0) < 1e-6):
            raise SystemExit("%s: voxel size %.3f looks unset: give --tomo-angpix" % (path, a))
        self.sign = -1.0 if bright else 1.0
        sl = self.v[:: max(1, self.nz // 16), :: 4, :: 4].astype(np.float64)
        self.mu, self.sd = float(sl.mean()), float(sl.std()) or 1.0
        self.size_A = np.array([self.nx, self.ny, self.nz]) * self.apix

    def close(self):
        self.m.close()


def masks(rc, r1, r2):
    h = int(math.ceil(r2))
    g = np.arange(-h, h + 1)
    d = np.sqrt(g[:, None, None] ** 2 + g[None, :, None] ** 2 + g[None, None, :] ** 2)
    return h, d <= rc, (d >= r1) & (d <= r2)


def contrast(t, vox, h, core, shell):
    """vox (n,3) x,y,z voxel coords -> (contrast, core min in whole-volume z); NaN where the box leaves the volume."""
    n = len(vox)
    c, cmin = np.full(n, np.nan), np.full(n, np.nan)
    iv = np.rint(vox).astype(int)
    for k, (x, y, z) in enumerate(iv):
        if x - h < 0 or y - h < 0 or z - h < 0 or x + h >= t.nx or y + h >= t.ny or z + h >= t.nz:
            continue
        cube = t.sign * np.asarray(t.v[z - h:z + h + 1, y - h:y + h + 1, x - h:x + h + 1], dtype=np.float64)
        s = cube[shell]
        sd = s.std()
        if sd <= 0:
            continue
        c[k] = (cube[core].mean() - s.mean()) / sd
        cmin[k] = (cube[core].min() - t.sign * t.mu) / t.sd
    return c, cmin


def auc_lower(a, b):
    """P(a < b) (+0.5 ties): how often a pick is darker than a random point."""
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    if not len(a) or not len(b):
        return float("nan")
    allv = np.concatenate([a, b])
    order = allv.argsort(kind="mergesort")
    ranks = np.empty(len(allv))
    ranks[order] = np.arange(1, len(allv) + 1)
    # average ranks for ties
    _, inv, cnt = np.unique(allv, return_inverse=True, return_counts=True)
    sums = np.bincount(inv, weights=ranks)
    ranks = (sums / cnt)[inv]
    ra = ranks[: len(a)].sum()
    u = ra - len(a) * (len(a) + 1) / 2.0
    return 1.0 - u / (len(a) * len(b))


def nearest(p, q, chunk=2048):
    """min distance from each row of p to q."""
    if not len(q):
        return np.full(len(p), np.inf)
    out = np.empty(len(p))
    for i in range(0, len(p), chunk):
        d2 = ((p[i:i + chunk, None, :] - q[None, :, :]) ** 2).sum(-1)
        out[i:i + chunk] = np.sqrt(d2.min(1))
    return out


def one_to_one(p, q, r, chunk=2048):
    """greedy one-to-one matches within r (closest pairs first)."""
    if not len(p) or not len(q):
        return 0
    pairs = []
    for i in range(0, len(p), chunk):
        d = np.sqrt(((p[i:i + chunk, None, :] - q[None, :, :]) ** 2).sum(-1))
        ii, jj = np.nonzero(d <= r)
        pairs.append(np.stack([d[ii, jj], ii + i, jj], 1))
    pr = np.concatenate(pairs) if pairs else np.zeros((0, 3))
    pr = pr[pr[:, 0].argsort()]
    up, uq, n = set(), set(), 0
    for _, i, j in pr:
        if i not in up and j not in uq:
            up.add(i); uq.add(j); n += 1
    return n


def find_tomo(tdir, pattern, ts):
    hits = sorted(glob.glob(os.path.join(tdir, pattern.format(ts=ts))), key=len)
    return hits[0] if hits else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--star", nargs="+", required=True, help="pick STAR file(s): one combined or one per series")
    ap.add_argument("--coords-angpix", type=float, default=None, help="pixel size of rlnCoordinateX/Y/Z in --star")
    ap.add_argument("--tomo-dir", default=None, help="directory of the tomograms (frame test, contrast filter)")
    ap.add_argument("--tomo-pattern", default="{ts}*.mrc", help="file name pattern in --tomo-dir (default {ts}*.mrc)")
    ap.add_argument("--tomo-angpix", type=float, default=None, help="override the tomogram header voxel size")
    ap.add_argument("--ts", default=None, help="comma-separated series to check (default: all with picks)")
    ap.add_argument("--top", type=int, default=None, help="use only the N picks with the highest rlnAutopickFigureOfMerit "
                    "in each series (to compare two pickers at equal counts)")
    ap.add_argument("--diameter-A", type=float, default=250.0, help="particle diameter in A (default 250)")
    ap.add_argument("--max-per-tomo", type=int, default=500, help="picks per tomogram for the frame test (default 500)")
    ap.add_argument("--n-random", type=int, default=1000, help="random positions per tomogram (default 1000)")
    ap.add_argument("--max-tomos", type=int, default=5, help="tomograms for the frame test (default 5; 0 = all)")
    ap.add_argument("--protein-bright", action="store_true", help="tomograms have bright protein (inverted contrast)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--ref", nargs="+", default=None, help="reference coordinate STAR file(s)")
    ap.add_argument("--ref-angpix", type=float, default=None, help="pixel size of rlnCoordinateX/Y/Z in --ref")
    ap.add_argument("--radii", default="50,100", help="match radii in A (default 50,100)")
    ap.add_argument("--shift-A", type=float, default=300.0, help="shifted-control offset in x and y, A (default 300)")
    ap.add_argument("--write", default=None, help="write picks with contrast z <= --max-cz to this STAR")
    ap.add_argument("--max-cz", type=float, default=-2.0, help="contrast z-score cut for --write (default -2)")
    ap.add_argument("--drop-gold", action="store_true", help="with --write: drop points whose core is gold-dark")
    ap.add_argument("--gold-z", type=float, default=-8.0, help="core minimum (whole-volume z) counted as gold")
    ap.add_argument("--json", default=None, help="write all numbers here")
    a = ap.parse_args()
    if not a.tomo_dir and not a.ref:
        ap.error("give --tomo-dir (frame test) and/or --ref (recall test)")
    if a.write and not a.tomo_dir:
        ap.error("--write needs --tomo-dir")
    rng = np.random.default_rng(a.seed)
    picks, files = read_points(a.star, a.coords_angpix)
    if a.top is not None:
        if a.top < 1:
            ap.error("--top must be at least 1")
        fom = []
        for p, _, b in files:
            if "_rlnAutopickFigureOfMerit" not in b.cols:
                raise SystemExit("--top: %s has no _rlnAutopickFigureOfMerit" % p)
            fom.append(b.floats("_rlnAutopickFigureOfMerit"))
        for ts, d in picks.items():
            if len(d["rows"]) < a.top:
                print("WARNING: %s has only %d picks, fewer than --top %d: not an equal-count comparison" % (ts, len(d["rows"]), a.top))
            k = np.argsort([-fom[f][r] for f, r in d["rows"]], kind="stable")[: a.top]
            d["xyz"] = d["xyz"][k]
            d["rows"] = [d["rows"][j] for j in k]
    series = sorted(picks) if not a.ts else [s for s in a.ts.split(",") if s in picks]
    if not series:
        print("no picks for the requested series"); return 2
    report = {"n_picks": int(sum(len(picks[s]["xyz"]) for s in series)), "series": len(series)}
    print("%d picks in %d series" % (report["n_picks"], len(series)))

    tomos = {}

    def tomo(ts):
        if ts not in tomos:
            p = find_tomo(a.tomo_dir, a.tomo_pattern, ts) if a.tomo_dir else None
            tomos[ts] = Tomo(p, a.tomo_angpix, a.protein_bright) if p else None
            if a.tomo_dir and not p:
                print("  %s: no tomogram matching %s" % (ts, a.tomo_pattern.format(ts=ts)))
        return tomos[ts]

    def to_A(ts, d):
        x = d["xyz"].copy()
        if d["centered"]:
            t = tomo(ts)
            if t is None:
                raise SystemExit("centered coordinates for %s need its tomogram (--tomo-dir)" % ts)
            x += t.size_A / 2.0
        return x

    verdict_rc = 0
    if a.tomo_dir:
        D = a.diameter_A
        frame_series = series if a.max_tomos == 0 else series[: a.max_tomos]
        arm_cz = {k: [] for k in ARMS}
        rand_cz, per = [], []
        for ts in frame_series:
            t = tomo(ts)
            if t is None:
                continue
            h, core, shell = masks(0.4 * D / t.apix, 0.6 * D / t.apix, 0.9 * D / t.apix)
            v = to_A(ts, picks[ts]) / t.apix
            if len(v) > a.max_per_tomo:
                v = v[rng.choice(len(v), a.max_per_tomo, replace=False)]
            lo = np.array([h, h, h]); hi = np.array([t.nx - h - 1, t.ny - h - 1, t.nz - h - 1])
            rv = rng.uniform(lo, hi, size=(a.n_random, 3))
            rc, _ = contrast(t, rv, h, core, shell)
            mu, sd = np.nanmean(rc), np.nanstd(rc) or 1.0
            arms = {"as_is": v, "mirror_z": v * [1, 1, -1] + [0, 0, t.nz - 1],
                    "mirror_y": v * [1, -1, 1] + [0, t.ny - 1, 0], "mirror_yz": v * [1, -1, -1] + [0, t.ny - 1, t.nz - 1]}
            row = {"ts": ts}
            for k, pts in arms.items():
                c, _ = contrast(t, pts, h, core, shell)
                cz = (c - mu) / sd
                arm_cz[k].append(cz)
                row[k] = float(np.nanmedian(cz)) if np.isfinite(cz).any() else float("nan")
            rand_cz.append((rc - mu) / sd)
            row["n"] = int(len(v)); row["n_inside"] = int(np.isfinite(arm_cz["as_is"][-1]).sum())
            per.append(row)
        if not per:
            print("frame test: no tomograms found"); return 2
        rz = np.concatenate(rand_cz)
        print("\nFRAME TEST (contrast z vs %d random points per tomogram; more negative = more density)" % a.n_random)
        print("  %-12s %6s %8s %9s %9s %9s" % ("series", "n", "as_is", "mirror_z", "mirror_y", "mirror_yz"))
        for r in per:
            print("  %-12s %6d %8.2f %9.2f %9.2f %9.2f" % (r["ts"], r["n_inside"], r["as_is"], r["mirror_z"],
                                                        r["mirror_y"], r["mirror_yz"]))
        summ = {}
        for k in ARMS:
            z = np.concatenate(arm_cz[k])
            z = z[np.isfinite(z)]
            summ[k] = {"n": int(len(z)), "median_cz": float(np.median(z)) if len(z) else float("nan"),
                       "frac_cz_le_-2": float((z <= -2).mean()) if len(z) else float("nan"),
                       "auc_vs_random": auc_lower(z, rz)}
        print("  pooled: " + "  ".join("%s median %.2f, AUC %.2f, %.0f%% <= -2" % (
            k, summ[k]["median_cz"], summ[k]["auc_vs_random"], 100 * summ[k]["frac_cz_le_-2"]) for k in ARMS))
        best = min(ARMS, key=lambda k: summ[k]["median_cz"] if np.isfinite(summ[k]["median_cz"]) else 9e9)
        others = [summ[k]["median_cz"] for k in ARMS if k != best]
        margin = min(others) - summ[best]["median_cz"]
        if summ[best]["auc_vs_random"] < 0.6 or margin < 0.3:
            verdict = ("INCONCLUSIVE: no arm is clearly on density (best %s, AUC %.2f, margin %.2f). Check the tomogram "
                       "matches the picks' alignment and pixel size, the particle diameter, and pick quality."
                       % (best, summ[best]["auc_vs_random"], margin))
            verdict_rc = 1
        elif best == "as_is":
            verdict = "FRAME OK: the picks sit on density and every mirrored copy is worse (margin %.2f z)." % margin
        else:
            verdict = ("MIRRORED: %s is on density, the picks as written are not (margin %.2f z). Apply that mirror "
                       "(z -> NZ-1-z and/or y -> NY-1-y in tomogram voxels) or re-run with the right output frame "
                       "before export." % (best, margin))
            verdict_rc = 1
        print("  " + verdict)
        report["frame_test"] = {"per_series": per, "pooled": summ, "best": best, "margin": margin, "verdict": verdict}

    if a.ref:
        refs, _ = read_points(a.ref, a.ref_angpix)
        radii = [float(r) for r in a.radii.split(",")]
        rs = sorted(set(refs) & set(series)) if a.ts else sorted(refs)
        n_lab = int(sum(len(refs[s]["xyz"]) for s in rs))
        n_lab_p = int(sum(len(refs[s]["xyz"]) for s in rs if s in picks))
        n_pk = int(sum(len(picks[s]["xyz"]) for s in rs if s in picks))
        missing = [s for s in rs if s not in picks]
        extra = [s for s in series if s not in refs]
        res = {r: dict(rec=0, rec_c=0, prec=0, m11=0, m11_c=0) for r in radii}
        for s in rs:
            q = to_A(s, refs[s])
            if s not in picks:
                continue
            p = to_A(s, picks[s])
            t = tomo(s) if a.tomo_dir else None
            ext = t.size_A[:2] if t is not None else np.maximum(p[:, :2].max(0), q[:, :2].max(0)) + 1.0
            pc = p.copy()
            pc[:, :2] = np.mod(pc[:, :2] + a.shift_A, ext)
            dq, dqc, dp = nearest(q, p), nearest(q, pc), nearest(p, q)
            for r in radii:
                res[r]["rec"] += int((dq <= r).sum()); res[r]["rec_c"] += int((dqc <= r).sum())
                res[r]["prec"] += int((dp <= r).sum())
                res[r]["m11"] += one_to_one(p, q, r); res[r]["m11_c"] += one_to_one(pc, q, r)
        print("\nREFERENCE TEST: %d labeled in %d series, %d picks in those series" % (n_lab, len(rs), n_pk))
        if missing:
            print("  %d reference series have no picks (count as misses): %s" % (len(missing), ",".join(missing[:10])))
        if extra:
            print("  %d picked series have no reference (left out of precision): %s" % (len(extra), ",".join(extra[:10])))
        for r in radii:
            x = res[r]
            pct = lambda k, n: 100.0 * k / n if n else float("nan")
            print("  within %g A: recall %d / %d = %.1f%%  (one-to-one %d; shifted control %d / %d = %.1f%%, "
                  "one-to-one %d; ~%d beyond chance)   precision %d / %d = %.1f%%"
                  % (r, x["rec"], n_lab, pct(x["rec"], n_lab), x["m11"], x["rec_c"], n_lab, pct(x["rec_c"], n_lab),
                     x["m11_c"], x["m11"] - x["m11_c"], x["prec"], n_pk, pct(x["prec"], n_pk)))
            if missing:
                print("      in the %d picked series only: recall %d / %d = %.1f%%"
                      % (len(rs) - len(missing), x["rec"], n_lab_p, pct(x["rec"], n_lab_p)))
        report["reference_test"] = {"n_labelled": n_lab, "n_labelled_picked_series": n_lab_p, "n_picks": n_pk, "series": rs, "missing": missing,
                                    "by_radius": {str(r): res[r] for r in radii}, "shift_A": a.shift_A}

    if a.write:
        keep_rows, n_all, n_out, n_gold = [], 0, 0, 0
        for ts in series:
            t = tomo(ts)
            if t is None:
                continue
            h, core, shell = masks(0.4 * a.diameter_A / t.apix, 0.6 * a.diameter_A / t.apix, 0.9 * a.diameter_A / t.apix)
            v = to_A(ts, picks[ts]) / t.apix
            lo = np.array([h, h, h]); hi = np.array([t.nx - h - 1, t.ny - h - 1, t.nz - h - 1])
            rc, _ = contrast(t, rng.uniform(lo, hi, size=(a.n_random, 3)), h, core, shell)
            mu, sd = np.nanmean(rc), np.nanstd(rc) or 1.0
            c, cmin = contrast(t, v, h, core, shell)
            cz = (c - mu) / sd
            n_all += len(v); n_out += int((~np.isfinite(cz)).sum())
            cz, cmin = (np.where(np.isfinite(x), x, np.inf) for x in (cz, cmin))   # unmeasurable: never kept, not gold
            gold = cmin < a.gold_z
            n_gold += int(gold.sum())
            ok = np.isfinite(cz) & (cz <= a.max_cz) & (~gold if a.drop_gold else True)
            for i in np.nonzero(ok)[0]:
                keep_rows.append((picks[ts]["rows"][i], cz[i]))
        p0, blocks, b0 = files[0]
        for p, _, b in files[1:]:
            if b.cols != b0.cols:
                raise SystemExit("--write: %s has different columns from %s" % (p, p0))
        out_rows = []
        for (fi, ri), z in keep_rows:
            out_rows.append(list(files[fi][2].rows[ri]) + ["%.3f" % z])
        b0.cols = list(b0.cols) + ["_rlnJoltLocalContrastZ"]
        b0.rows = out_rows
        starlite.write(a.write, blocks)
        print("\nCONTRAST FILTER: kept %d / %d picks with contrast z <= %g%s (%d too close to the edge to measure, "
              "%d gold-like) -> %s" % (len(out_rows), n_all, a.max_cz, ", gold dropped" if a.drop_gold else "",
                                       n_out, n_gold, a.write))
        report["filter"] = {"kept": len(out_rows), "of": n_all, "max_cz": a.max_cz, "edge": n_out, "gold": n_gold,
                            "out": os.path.abspath(a.write)}
    for t in tomos.values():
        if t is not None:
            t.close()
    if a.json:
        with open(a.json, "w") as f:
            json.dump(report, f, indent=1, default=float)
    return verdict_rc


if __name__ == "__main__":
    sys.exit(main())
