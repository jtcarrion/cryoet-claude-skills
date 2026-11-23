#!/usr/bin/env python3
"""jolt_status.py -- per-series table of a JOLT run from run_status.json + particle counts (stdlib, Python 3.6+).

    jolt_status.py <JOLT project dir | its joint_optimize dir> [--fom 0.4,0.5] [--brief] [--json OUT]

Columns: 2D picks, MLESAC candidates after the likelihood gate, 3D points, particles written, bundle-adjustment
status, pick noise sigma (px), refined .xf written, FOM status, output frame, max |refined shift change| (px), and
with --fom the particles kept at each FOM cut (to show the user counts before choosing a filter).
Flags tilt series that need attention: an error, BA not ok, FOM fallback, 0 particles (if the MLESAC likelihood
gate passed 0 candidates, suspect a too-small --mlesac_search_radius), no refined .xf, or a missing run_status.json.
Read-only. Exit 0 = every series ok, 1 = some need attention, 2 = nothing found.
"""
import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "_lib"))
import starlite  # noqa: E402


def jo_dir(path):
    if os.path.isfile(os.path.join(path, "jolt.yaml")) and os.path.isdir(os.path.join(path, "joint_optimize")):
        return os.path.join(path, "joint_optimize"), path
    parent = os.path.dirname(os.path.abspath(path))
    return path, parent if os.path.isfile(os.path.join(parent, "jolt.yaml")) else None


def star_rows(path, col=None):
    """(n_rows, list of float values of col or None)."""
    try:
        blocks = starlite.read(path)
        b = starlite.particles(blocks)
    except (KeyError, OSError, ValueError, IndexError):
        return None, None
    vals = None
    if col and ("_" + col) in b.cols:
        try:
            vals = b.floats("_" + col)
        except ValueError:
            vals = None
    return len(b.rows), vals


def count_picks(jproj, ts):
    if not jproj:
        return None
    p = os.path.join(jproj, "detect_2d", ts, ts + "_picks.star")
    if not os.path.isfile(p):
        return None
    n, _ = star_rows(p)
    return n


def g(d, *keys):
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", help="JOLT project dir (with jolt.yaml) or a joint_optimize output dir")
    ap.add_argument("--fom", default="", help="comma-separated FOM cuts to count, e.g. 0.4,0.5")
    ap.add_argument("--brief", action="store_true", help="totals and attention list only")
    ap.add_argument("--json", default=None, help="also write the table as JSON here")
    a = ap.parse_args()
    root, jproj = jo_dir(a.path)
    if not os.path.isdir(root):
        print("no such directory: %s" % root)
        return 2
    cuts = [float(c) for c in a.fom.split(",") if c.strip()]
    summary = {}
    sp = os.path.join(root, "summary.json")
    if os.path.isfile(sp):
        try:
            summary = json.load(open(sp))
        except ValueError:
            summary = {}
    names = sorted(set([os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(root, "*", "run_status.json"))]
                       + [os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(root, "*", "*_particles.star"))]
                       + list(summary)))
    if not names:
        print("no JOLT outputs in %s" % root)
        return 2
    rows, attention = [], []
    for ts in names:
        d = os.path.join(root, ts)
        st = {}
        sfile = os.path.join(d, "run_status.json")
        if os.path.isfile(sfile):
            try:
                st = json.load(open(sfile))
            except ValueError:
                st = {"error": "unreadable run_status.json"}
        s = summary.get(ts, {}) if isinstance(summary.get(ts), dict) else {}
        n_star, fom = star_rows(os.path.join(d, ts + "_particles.star"), "rlnAutopickFigureOfMerit")
        dx, dy = g(st, "xf_shift_change_px", "dx") or [], g(st, "xf_shift_change_px", "dy") or []
        shift = max([(x * x + y * y) ** 0.5 for x, y in zip(dx, dy)] or [0.0]) if dx else None
        frame = g(st, "output_frame", "name") if isinstance(st.get("output_frame"), dict) else st.get("output_frame")
        r = {
            "ts": ts,
            "picks_2d": st.get("n_picks", count_picks(jproj, ts)),
            "after_lik_gate": g(st, "mlesac", "stage_counts", "n_candidates_after_likelihood_gate"),
            "points_3d": g(st, "mlesac", "n_points"),
            "particles": st.get("n_particles", s.get("n_particles", n_star)),
            "ba": g(st, "ba", "status") or s.get("ba_status"),
            "sigma_px": g(st, "ba", "sigma_px") or g(st, "ba", "noise_model", "sigma_px") or s.get("sigma_px"),
            "xf": os.path.isfile(os.path.join(d, ts + ".xf")),
            "fom_status": g(st, "fom", "status") or s.get("fom_status"),
            "frame": frame or s.get("output_frame"),
            "max_shift_px": shift,
            "error": st.get("error") or s.get("error"),
        }
        for c in cuts:
            r["fom>=%g" % c] = sum(1 for v in fom if v >= c) if fom is not None else None
        why = []
        if r["error"]:
            why.append("error: %s" % str(r["error"]).splitlines()[0][:80])
        if not st:
            why.append("no run_status.json")
        if r["ba"] not in (None, "ok"):
            why.append("BA %s" % r["ba"])
        if r["fom_status"] not in (None, "ok"):
            why.append("FOM %s" % r["fom_status"])
        if st and not r["particles"]:
            why.append("0 particles" + (" (likelihood gate passed 0: --mlesac_search_radius too small?)"
                                        if r["after_lik_gate"] == 0 else ""))
        if st and not r["xf"]:
            why.append("no refined .xf (keeps the input alignment)")
        if r["max_shift_px"] is not None and r["max_shift_px"] > 6:
            why.append("a tilt moved %.1f px" % r["max_shift_px"])
        # warp frame: the z center must be ~NZ/2. A Warp XML whose DimensionsAngstrom thickness is still WarpTools'
        # placeholder (1 A) makes JOLT versions without the fix put it at ~0 -> every particle off by NZ/2.
        of = st.get("output_frame") if isinstance(st.get("output_frame"), dict) else {}
        cin, cout = of.get("center_in_xyz"), of.get("center_out_xyz")
        if of.get("name") == "warp" and cin and cout:
            nz = 2.0 * float(cin[2]) + 1.0                      # center_in z = (NZ - 1) / 2
            if abs(float(cout[2]) - nz / 2.0) > 2.0:
                why.append("warp z center %.2f, expected ~%.1f (= NZ/2): Warp XML thickness is probably a "
                           "placeholder; shift z by %+.2f or rerun with a fixed JOLT (see references/frames-and-alignment.md)"
                           % (float(cout[2]), nz / 2.0, nz / 2.0 - float(cout[2])))
        r["attention"] = "; ".join(why)
        if why:
            attention.append((ts, r["attention"]))
        rows.append(r)

    cols = ["ts", "picks_2d", "after_lik_gate", "points_3d", "particles", "ba", "sigma_px", "xf", "fom_status",
            "frame", "max_shift_px"] + ["fom>=%g" % c for c in cuts]

    def fmt(v):
        if v is None:
            return "-"
        if isinstance(v, bool):
            return "yes" if v else "NO"
        if isinstance(v, float):
            return "%.2f" % v
        return str(v)

    if not a.brief:
        table = [cols] + [[fmt(r[c]) for c in cols] for r in rows]
        w = [max(len(t[i]) for t in table) for i in range(len(cols))]
        for t in table:
            print("  ".join(x.rjust(w[i]) if i else x.ljust(w[i]) for i, x in enumerate(t)))
        print()
    tot = sum(r["particles"] or 0 for r in rows)
    frames = sorted(set(str(r["frame"]) for r in rows if r["frame"]))
    print("%d tilt series, %d particles, frame(s): %s, refined .xf for %d" %
          (len(rows), tot, ",".join(frames) or "-", sum(1 for r in rows if r["xf"])))
    for c in cuts:
        k = "fom>=%g" % c
        print("  FOM >= %g keeps %d / %d" % (c, sum(r[k] or 0 for r in rows), tot))
    for ts, why in attention:
        print("ATTENTION %s: %s" % (ts, why))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rows, f, indent=1)
    return 1 if attention else 0


if __name__ == "__main__":
    sys.exit(main())
