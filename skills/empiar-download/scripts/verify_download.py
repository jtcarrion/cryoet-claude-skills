#!/usr/bin/env python3
"""Verify a download against expected.tsv (relpath<TAB>bytes): every file present with the exact byte size.

Exit 0 only if all files match. Also flags leftover rsync partial/temp files (.name.XXXXXX) next to expected files.
"""
import argparse, os, sys


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("expected_tsv", help="relpath<TAB>bytes from select_files.py")
    ap.add_argument("dest", help="download root")
    a = ap.parse_args()
    exp, dest = a.expected_tsv, a.dest
    n = ok = tot = 0
    bad = []
    dirs = set()
    with open(exp) as fh:
        for ln in fh:
            if not ln.strip():
                continue
            p, b = ln.rstrip("\n").split("\t")[:2]
            b = int(b)
            n += 1
            f = os.path.join(dest, p)
            dirs.add(os.path.dirname(f))
            s = os.path.getsize(f) if os.path.exists(f) else None
            if s == b:
                ok += 1
                tot += s
            else:
                bad.append((p, s, b))
    temps = [os.path.join(d, x) for d in dirs if os.path.isdir(d) for x in os.listdir(d)
             if x.startswith(".") and len(x.rsplit(".", 1)[-1]) == 6]
    print("verify: %d expected, %d OK (%d bytes = %.2f GB), %d bad/missing, %d rsync temp files" % (
        n, ok, tot, tot / 1e9, len(bad), len(temps)))
    for p, s, b in bad[:20]:
        print("  BAD %s local=%s expected=%d" % (p, s, b))
    sys.exit(0 if not bad else 1)


if __name__ == "__main__":
    main()
