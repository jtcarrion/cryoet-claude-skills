#!/usr/bin/env python3
"""Summarise SerialEM .mdoc files: acquisition parameters per tilt series, plus naming and count cross-checks.

- One row per mdoc: tilts, min/max angle, step, scheme (dose-symmetric / unidirectional / bidirectional), tilt axis,
  pixel size, voltage, dose per tilt and total, target defocus values, frames per tilt, first date, ImageFile.
- --manifest: are the mdoc SubFramePath basenames present in the deposited file tree? "renamed" means the frames
  were renamed at deposition and the mdocs must be rewritten before Warp/RELION import.
- --tilt-dir: count lines in <TS>.rawtlt / .tlt / .xf found directly in DIR, to spot count mismatches
  (e.g. an .xf with one row more than the tilt list).
"""
import argparse, glob, os, re, sys


def scheme(angles, step):
    """Order-based guess. Dose-symmetric starts near the middle and |angle| grows; robust to excluded tilts."""
    if len(angles) < 4:
        return "?"
    d = [b - a for a, b in zip(angles, angles[1:])]
    if sum(1 for x in d if x > 0) >= 0.9 * len(d) or sum(1 for x in d if x < 0) >= 0.9 * len(d):
        return "unidirectional"
    c = angles[0]  # dose-symmetric grows outward from its starting angle (0 or the lamella pretilt)
    lo, hi = min(angles), max(angles)
    grow = sum(1 for a, b in zip(angles, angles[1:]) if abs(b - c) >= abs(a - c) - step / 2.0)
    side = [1 if a > c + step / 2.0 else (-1 if a < c - step / 2.0 else 0) for a in angles]
    side = [x for x in side if x]
    switches = sum(1 for a, b in zip(side, side[1:]) if a != b)  # bidirectional switches side once
    if lo + 0.3 * (hi - lo) <= c <= hi - 0.3 * (hi - lo) and grow >= 0.85 * len(d) and switches >= len(d) / 6.0:
        return "dose-symmetric"
    return "bidirectional"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mdoc_dir")
    ap.add_argument("--manifest", help="EMPIAR manifest TSV: check SubFramePath names exist in the deposited tree")
    ap.add_argument("--tilt-dir", help="directory holding <TS>.rawtlt / .tlt / .xf to cross-check counts")
    ap.add_argument("--out", help="write the table as TSV")
    a = ap.parse_args()
    mdir, tdir = a.mdoc_dir, a.tilt_dir
    names = set()
    if a.manifest:
        with open(a.manifest) as fh:
            next(fh)
            names = {ln.split("\t")[0].rsplit("/", 1)[-1] for ln in fh}
    files = sorted(glob.glob(os.path.join(mdir, "*.mdoc")))
    if not files:
        sys.exit("no .mdoc in %s" % mdir)
    hdr = ["ts", "tilts", "min", "max", "step", "scheme", "axis", "apix", "kV", "dose_per_tilt", "total_dose",
           "target_defocus", "frames", "date", "image_file", "subframes_in_tree", "rawtlt", "tlt", "xf"]
    out = []
    for f in files:
        t = open(f, errors="replace").read()
        ts = os.path.basename(f).split(".")[0]
        ang = [float(x) for x in re.findall(r"^TiltAngle\s*=\s*(\S+)", t, re.M)]
        dose = [float(x) for x in re.findall(r"^ExposureDose\s*=\s*(\S+)", t, re.M)]
        g = lambda pat: (re.search(pat, t, re.M).group(1) if re.search(pat, t, re.M) else "")
        sa = sorted(ang)
        gaps = sorted(b - x for x, b in zip(sa, sa[1:]) if b - x > 0.1)
        step = round(gaps[len(gaps) // 2], 1) if gaps else 0  # median gap: robust to refined, non-integer angles
        subs = [re.split(r"[\\/]", s.strip())[-1] for s in re.findall(r"^SubFramePath\s*=\s*(.+)$", t, re.M)]
        if names and subs:
            hit = sum(1 for s in subs if s in names)
            intree = "all" if hit == len(subs) else ("renamed" if hit == 0 else "%d/%d" % (hit, len(subs)))
        else:
            intree = "n/a"
        cnt = {}
        for ext in ("rawtlt", "tlt", "xf"):
            p = os.path.join(tdir, "%s.%s" % (ts, ext)) if tdir else ""
            cnt[ext] = str(sum(1 for ln in open(p) if ln.strip())) if p and os.path.exists(p) else ""
        out.append([ts, len(ang), round(min(ang), 1) if ang else "", round(max(ang), 1) if ang else "", step,
                    scheme(ang, step or 1), g(r"Tilt axis angle\s*=\s*([-\d.]+)"), g(r"^PixelSpacing\s*=\s*(\S+)"),
                    g(r"^Voltage\s*=\s*(\S+)"), round(sum(dose) / len(dose), 3) if dose else "",
                    round(sum(dose), 1) if dose else "", "/".join(sorted(set(re.findall(r"^TargetDefocus\s*=\s*(\S+)", t, re.M)))),
                    g(r"^NumSubFrames\s*=\s*(\S+)"), g(r"^DateTime\s*=\s*(.+)$").strip(), g(r"^ImageFile\s*=\s*(\S+)"),
                    intree, cnt["rawtlt"], cnt["tlt"], cnt["xf"]])
    lines = ["\t".join(hdr)] + ["\t".join(str(x) for x in r) for r in out]
    if a.out:
        open(a.out, "w").write("\n".join(lines) + "\n")
    for ln in lines:
        print(ln)
    for r in out:
        got = [(ext, int(v)) for ext, v in (("rawtlt", r[16]), ("tlt", r[17]), ("xf", r[18])) if v]
        if len(set(v for _, v in got)) > 1:
            print("MISMATCH %s: tilt files disagree %s (mdoc has %d tilts) - IMOD/JOLT/Warp import will refuse or misassign"
                  % (r[0], dict(got), r[1]))
        elif got and got[0][1] != r[1]:
            print("info %s: tilt files have %d rows vs %d mdoc tilts (tilts excluded after acquisition?)" % (r[0], got[0][1], r[1]))


if __name__ == "__main__":
    main()
