#!/usr/bin/env python3
"""Convert deposited particle coordinate lists (CSV / whitespace text, one file per tomogram) into one STAR file,
keeping the deposited coordinate frame explicit. Meant for ground truth that will be scored later (blind).

Each input file gives x, y, z in voxels of a deposited tomogram (columns chosen with --cols, 1-based, default 1,2,3;
',' ';' tab or spaces; header/comment lines are skipped). The tomogram name comes from the file name: the part
matched by --name-regex (default: everything before the first '_<letters>' suffix, e.g. TS_0001_fas.csv -> TS_0001).

Output columns: rlnTomoName, rlnCoordinateX/Y/Z (as deposited), and - when the deposited tomogram dims are known
(--dims-tsv with columns tomo nx ny nz, or --dims nx,ny,nz for all) - rlnCenteredCoordinateX/Y/ZAngst =
(coord - dim/2) * --voxel-angstrom. The header comment records the frame. Points outside [0, dim) are counted and
reported (a non-zero count usually means swapped columns or the wrong dims). The centered coordinates are still in
the DEPOSITED tomogram frame; mapping them onto a new reconstruction (size, center, Z flip) is a separate, checked
step. Stdlib only, Python 3.6+.

Example:
  coords_to_star.py ground_truth_BLIND/VPP_fas.star ground_truth_BLIND/csv/TS_*_fas.csv --voxel-angstrom 13.4808 \
      --dims-tsv manifest/deposited_tomogram_dims.tsv --frame "bin-4 IMOD tomogram, EMPIAR-10988 VPP"
"""
import argparse, os, re, sys


def read_points(path, cols):
    pts = []
    with open(path) as fh:
        for ln in fh:
            s = ln.strip()
            if not s or s[0] in "#;_":
                continue
            parts = [p for p in re.split(r"[,;\s]+", s) if p]
            try:
                pts.append(tuple(float(parts[c - 1]) for c in cols))
            except (ValueError, IndexError):
                continue  # header line or malformed row
    return pts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out_star")
    ap.add_argument("inputs", nargs="+", help="coordinate files, one per tomogram")
    ap.add_argument("--voxel-angstrom", type=float, required=True,
                    help="voxel size of the deposited tomogram the coordinates refer to (e.g. 4 x 3.3702)")
    ap.add_argument("--cols", default="1,2,3", help="1-based x,y,z columns (default 1,2,3)")
    ap.add_argument("--name-regex", default=r"^(.+?)_[A-Za-z]",
                    help="regex whose group 1 is the tomogram name, applied to the file name")
    ap.add_argument("--dims-tsv", help="TSV of deposited tomogram dims: columns tomo,nx,ny,nz, or the output of mrc_headers.py")
    ap.add_argument("--dims", help="nx,ny,nz used for every tomogram")
    ap.add_argument("--frame", default="", help="free text describing the frame, written into the header")
    a = ap.parse_args()
    cols = [int(c) for c in a.cols.split(",")]
    dims = {}
    if a.dims_tsv:
        with open(a.dims_tsv) as fh:
            hdr = fh.readline().rstrip("\n").split("\t")
            key = "tomo" if "tomo" in hdr else "path"  # mrc_headers.py output has 'path': name = basename w/o ext
            i = {k: hdr.index(k) for k in (key, "nx", "ny", "nz")}
            for ln in fh:
                c = ln.rstrip("\n").split("\t")
                if len(c) > max(i.values()) and c[i["nx"]]:
                    name = c[i[key]] if key == "tomo" else os.path.splitext(os.path.basename(c[i[key]]))[0]
                    dims[name] = (int(c[i["nx"]]), int(c[i["ny"]]), int(c[i["nz"]]))
    fixed = tuple(int(x) for x in a.dims.split(",")) if a.dims else None
    rows, summary, bad_total = [], [], 0
    for f in sorted(a.inputs):
        m = re.search(a.name_regex, os.path.basename(f))
        tomo = m.group(1) if m else os.path.splitext(os.path.basename(f))[0]
        pts = read_points(f, cols)
        d = dims.get(tomo, fixed)
        bad = 0
        for x, y, z in pts:
            if d:
                if not (0 <= x < d[0] and 0 <= y < d[1] and 0 <= z < d[2]):
                    bad += 1
                c = tuple((v - n / 2.0) * a.voxel_angstrom for v, n in zip((x, y, z), d))
            else:
                c = None
            rows.append((tomo, x, y, z, c))
        bad_total += bad
        zs = sorted(p[2] for p in pts)
        summary.append((tomo, len(pts), bad, d, zs[0] if zs else None, zs[-1] if zs else None))
    if not rows:
        sys.exit("no coordinates read - check --cols and the file format")
    have_c = all(r[4] is not None for r in rows)
    os.makedirs(os.path.dirname(os.path.abspath(a.out_star)), exist_ok=True)
    with open(a.out_star, "w") as fh:
        fh.write("# Deposited particle coordinates converted by coords_to_star.py - BLIND ground truth: scoring only.\n")
        fh.write("# Frame: %s; voxel %.4f A; rlnCoordinate* are deposited voxels.\n" % (a.frame or "deposited tomogram", a.voxel_angstrom))
        if have_c:
            fh.write("# rlnCentered*Angst = (coord - dim/2) * voxel, still in the deposited tomogram frame.\n")
        fh.write("\ndata_particles\n\nloop_\n")
        names = ["rlnTomoName", "rlnCoordinateX", "rlnCoordinateY", "rlnCoordinateZ"]
        if have_c:
            names += ["rlnCenteredCoordinateXAngst", "rlnCenteredCoordinateYAngst", "rlnCenteredCoordinateZAngst"]
        for i, n in enumerate(names, 1):
            fh.write("_%s #%d\n" % (n, i))
        for t, x, y, z, c in rows:
            line = "%s\t%.1f\t%.1f\t%.1f" % (t, x, y, z)
            if have_c:
                line += "\t%.2f\t%.2f\t%.2f" % c
            fh.write(line + "\n")
    print("%s: %d particles in %d tomograms%s; out-of-bounds points: %s" % (
        a.out_star, len(rows), len(summary), "" if have_c else " (no dims: centered columns omitted)",
        bad_total if (dims or fixed) else "n/a"))
    for t, n, bad, d, z0, z1 in summary:
        print("  %-14s %6d  dims=%s  z=%s..%s  out=%d" % (t, n, "x".join(map(str, d)) if d else "?", z0, z1, bad))
    sys.exit(1 if bad_total else 0)


if __name__ == "__main__":
    main()
