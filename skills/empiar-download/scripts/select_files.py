#!/usr/bin/env python3
"""Select files from an EMPIAR manifest and write rsync download lists (size-balanced streams) + expected sizes.

Usage:
  "$CRYOET_PYTHON" select_files.py <manifest.tsv> <lists_dir> --prefix data/ \
      --include '^data/DEF/frames/' --include '\.mdoc$' --exclude '/labels/.*\.mrc$' [--streams 3] [--small 2000000]

- Regexes match the FULL manifest path (relative to world_availability/<id>/). A file is selected if it matches any
  --include and no --exclude. With no --include, everything not excluded is selected.
- --prefix: the rsync source is world_availability/<id>/<prefix>; list paths are written relative to it, so the
  local tree mirrors the entry below the prefix (e.g. --prefix data/ -> raw_data/DEF/frames/...). Selected files
  outside the prefix are an error.
- Writes: list_meta.txt (files <= --small bytes), list_big_<i>.txt (greedy size-balanced), expected.tsv
  (relpath<TAB>bytes, used by verify_download.py), and prints a selected / not-selected summary.
"""
import argparse, collections, os, re, sys


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("manifest")
    ap.add_argument("lists_dir")
    ap.add_argument("--prefix", default="")
    ap.add_argument("--include", action="append", default=[])
    ap.add_argument("--exclude", action="append", default=[])
    ap.add_argument("--streams", type=int, default=3)
    ap.add_argument("--small", type=int, default=2000000)
    a = ap.parse_args()
    inc = [re.compile(x) for x in a.include]
    exc = [re.compile(x) for x in a.exclude]
    rows = []
    with open(a.manifest) as fh:
        next(fh)
        for ln in fh:
            p, b = ln.rstrip("\n").split("\t")
            rows.append((p, int(b)))
    sel, rest = [], []
    for p, b in rows:
        ok = (not inc or any(r.search(p) for r in inc)) and not any(r.search(p) for r in exc)
        (sel if ok else rest).append((p, b))
    if not sel:
        sys.exit("nothing selected - check the regexes against the manifest paths")
    bad = [p for p, _ in sel if not p.startswith(a.prefix)]
    if bad:
        sys.exit("%d selected files are outside --prefix %r, e.g. %s" % (len(bad), a.prefix, bad[0]))
    rel = [(p[len(a.prefix):], b) for p, b in sel]
    small = sorted(x for x in rel if x[1] <= a.small)
    big = sorted((x for x in rel if x[1] > a.small), key=lambda x: -x[1])
    n = max(1, a.streams)
    streams, tot = [[] for _ in range(n)], [0] * n
    for x in big:
        i = tot.index(min(tot))
        streams[i].append(x)
        tot[i] += x[1]
    os.makedirs(a.lists_dir, exist_ok=True)
    for f in os.listdir(a.lists_dir):  # stale stream lists from an earlier selection would be downloaded too
        if f.startswith("list_big_") and f.endswith(".txt"):
            os.remove(os.path.join(a.lists_dir, f))
    with open(os.path.join(a.lists_dir, "list_meta.txt"), "w") as fh:
        fh.write("".join(p + "\n" for p, _ in small))
    for i, s in enumerate(streams):
        if s:
            with open(os.path.join(a.lists_dir, "list_big_%d.txt" % i), "w") as fh:
                fh.write("".join(p + "\n" for p, _ in sorted(s)))
    with open(os.path.join(a.lists_dir, "expected.tsv"), "w") as fh:
        fh.write("".join("%s\t%d\n" % x for x in sorted(rel)))
    st = sum(b for _, b in rel)
    print("SELECTED %d files, %d bytes = %.2f GB (%.2f GiB)" % (len(rel), st, st / 1e9, st / 2**30))
    print("  meta stream: %d files (%.1f MB); big streams: %s GB" % (
        len(small), sum(b for _, b in small) / 1e6, [round(t / 1e9, 2) for t in tot if t]))
    for label, group in (("selected", sel), ("NOT selected", rest)):
        agg = collections.OrderedDict()
        for p, b in group:
            d = p.rpartition("/")[0] or "."
            m = re.search(r"(\.[A-Za-z0-9]+)$", p)
            k = (d, m.group(1).lower() if m else "(none)")
            c, s = agg.get(k, (0, 0))
            agg[k] = (c + 1, s + b)
        print("\n%s by folder/ext:" % label)
        for (d, e), (c, s) in sorted(agg.items()):
            print("  %-50s %-7s %6d %9.3f GB" % (d, e, c, s / 1e9))
    for mbps in (1.5, 5):  # aggregate rates seen from EBI with 3-4 rsync streams; measure your own and say so
        print("ETA at %g MB/s aggregate: %.1f h" % (mbps, st / 1e6 / mbps / 3600))


if __name__ == "__main__":
    main()
