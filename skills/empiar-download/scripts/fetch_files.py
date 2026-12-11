#!/usr/bin/env python3
"""Download a SMALL set of EMPIAR files (mdocs, .xf/.tlt, particle lists, READMEs) over anonymous FTP in one curl
session, then verify every file's exact byte size.

<list.tsv> is relpath<TAB>bytes (relative to world_availability/<id>/<prefix>), e.g. expected.tsv from
select_files.py. Files already present with the right size are skipped; files in the cache are copied from it;
the rest are fetched (up to 3 rounds). Refuses selections over 2 GB: bulk data goes through download.sbatch.
Uses FTP on purpose - the HTTPS mirror of the same tree refuses connections after a burst of requests.
Stdlib only, Python 3.6+.
"""
import argparse, os, shutil, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import empiar_common as ec  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entry")
    ap.add_argument("list_tsv", help="relpath<TAB>bytes")
    ap.add_argument("dest", help="destination root (files land at dest/relpath)")
    ap.add_argument("--prefix", default="", help="list paths are relative to world_availability/<id>/<prefix>")
    ec.add_common_args(ap)
    a = ap.parse_args()
    eid = ec.norm_id(a.entry)
    want = ec.read_manifest(a.list_tsv)
    tot = sum(b for _, b in want)
    if tot > 2e9:
        sys.exit("selection is %.1f GB: use download.sbatch (transfer job), not fetch_files.py" % (tot / 1e9))
    cfiles = ec.entry_dir(a, eid, "files")

    def missing():
        out = []
        for p, b in want:
            f = os.path.join(a.dest, p)
            if not (os.path.isfile(f) and os.path.getsize(f) == b):
                out.append((p, b))
        return out

    for p, b in missing():  # cache first
        c = cfiles and os.path.join(cfiles, a.prefix + p)
        if c and os.path.isfile(c) and os.path.getsize(c) == b:
            os.makedirs(os.path.dirname(os.path.join(a.dest, p)), exist_ok=True)
            shutil.copy(c, os.path.join(a.dest, p))
    for rnd in range(3):
        todo = missing()
        if not todo:
            break
        if ec.is_offline(a):
            break
        print("round %d: fetching %d files over FTP" % (rnd + 1, len(todo)))
        ec.curl_batch([(ec.FTP_URL % eid + a.prefix + p, os.path.join(a.dest, p), None) for p, _ in todo])
        time.sleep(2)
    todo = missing()
    if cfiles:  # remember what we fetched
        for p, b in want:
            src, c = os.path.join(a.dest, p), os.path.join(cfiles, a.prefix + p)
            if os.path.isfile(src) and os.path.getsize(src) == b and not os.path.isfile(c):
                os.makedirs(os.path.dirname(c), exist_ok=True)
                shutil.copy(src, c)
    print("%d/%d files present with exact size%s" % (len(want) - len(todo), len(want),
          "" if not todo else "; MISSING %d, e.g. %s%s" % (len(todo), todo[0][0],
                                                           " (offline: not in cache)" if ec.is_offline(a) else "")))
    sys.exit(1 if todo else 0)


if __name__ == "__main__":
    main()
