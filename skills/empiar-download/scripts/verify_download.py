#!/usr/bin/env python3
"""Verify a download against expected.tsv (relpath<TAB>bytes).

Level 1 (always):      every file present with the exact byte size; leftover rsync temp files (.name.XXXXXX) reported.
Level 2 (default):     scan file contents for EBI's storage error text. When EBI's own storage connection drops, its
                       server can write a short '<Error><Code>...' XML message INTO the file data: the size stays
                       exact and rsync exits 0, so size checks pass on a corrupt file. Reads every file once
                       (--no-scan skips it, e.g. for a quick progress check while a transfer runs).
Level 3 (--checksum):  full checksum of every file against EBI with rsync -c -n, in small batches because EBI resets
                       long silent checksum requests. Files that could not be checked are reported, never counted as
                       good. A 'differs' can be a false alarm (EBI read error): re-fetch and compare before judging.

--bad-out FILE writes the relpaths that need fetching again. A damaged file has the right size and date, so re-running
rsync SKIPS it: move it away first (download.sbatch does this). Exit 0 only if every requested check passed.
Stdlib only, Python 3.6+.
"""
import argparse, os, re, subprocess, sys, tempfile, time

MARK = b"<Error><Code>"
TEMP = re.compile(r"^\..+\.[A-Za-z0-9]{6}$")


def has_error_text(path, chunk=8 << 20):
    tail = b""
    with open(path, "rb") as fh:
        while True:
            buf = fh.read(chunk)
            if not buf:
                return False
            if MARK in tail + buf:
                return True
            tail = buf[-(len(MARK) - 1):]


def checksum(files, src, dest, batch, tries, wait):
    """-> (differing relpaths, relpaths that could not be checked)"""
    differ, unchecked = [], []
    for i in range(0, len(files), batch):
        part = files[i:i + batch]
        fd, lst = tempfile.mkstemp(suffix=".lst")
        with os.fdopen(fd, "w") as fh:
            fh.write("".join(p + "\n" for p in part))
        try:
            for k in range(tries):
                r = subprocess.run(["rsync", "-c", "-n", "-lt", "--out-format=%i %n", "--timeout=900", "--no-motd",
                                    "--files-from=" + lst, src, dest.rstrip("/") + "/"],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
                if r.returncode == 0:
                    differ += [ln.split(" ", 1)[1] for ln in r.stdout.splitlines() if ln.startswith(">f")]
                    break
                if k + 1 < tries:
                    time.sleep(wait * (k + 1))
            else:
                unchecked += part
        finally:
            os.unlink(lst)
    return differ, unchecked


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("expected_tsv", help="relpath<TAB>bytes from select_files.py")
    ap.add_argument("dest", help="download root")
    ap.add_argument("--no-scan", action="store_true", help="sizes only; does NOT prove the files are intact")
    ap.add_argument("--checksum", metavar="RSYNC_URL",
                    help="also checksum against EBI: rsync://ftp.ebi.ac.uk/empiar/world_availability/<id>/<prefix>")
    ap.add_argument("--batch", type=int, default=8, help="files per checksum request (default 8)")
    ap.add_argument("--tries", type=int, default=5)
    ap.add_argument("--wait", type=int, default=20, help="seconds before the first checksum retry")
    ap.add_argument("--bad-out", help="write relpaths to fetch again (missing, wrong size, damaged, differing)")
    a = ap.parse_args()
    n = tot = 0
    bad, good, dirs = [], [], set()
    with open(a.expected_tsv) as fh:
        for ln in fh:
            if not ln.strip():
                continue
            p, b = ln.rstrip("\n").split("\t")[:2]
            b = int(b)
            n += 1
            f = os.path.join(a.dest, p)
            dirs.add(os.path.dirname(f))
            s = os.path.getsize(f) if os.path.isfile(f) else None
            if s == b:
                good.append(p)
                tot += s
            else:
                bad.append((p, s, b))
    if not n:
        sys.exit("verify: %s lists no files" % a.expected_tsv)
    temps = [os.path.join(d, x) for d in sorted(dirs) if os.path.isdir(d) for x in os.listdir(d) if TEMP.match(x)]
    print("verify: %d expected, %d exact size (%d bytes = %.2f GB), %d bad/missing, %d rsync temp files" % (
        n, len(good), tot, tot / 1e9, len(bad), len(temps)))
    for p, s, b in bad[:20]:
        print("  BAD %s local=%s expected=%d" % (p, s, b))
    damaged, differ, unchecked = [], [], []
    if a.no_scan:
        print("content scan: SKIPPED (sizes alone do not prove the files are intact)")
    else:
        damaged = [p for p in good if has_error_text(os.path.join(a.dest, p))]
        print("content scan: %d files read, %d contain EBI error text" % (len(good), len(damaged)))
        for p in damaged[:20]:
            print("  DAMAGED %s" % p)
    if a.checksum:
        differ, unchecked = checksum(good, a.checksum, a.dest, a.batch, a.tries, a.wait)
        print("checksum: %d checked against EBI, %d differ, %d NOT CHECKED" % (
            len(good) - len(unchecked), len(differ), len(unchecked)))
        for p in differ[:20]:
            print("  DIFFERS %s" % p)
    if a.bad_out:
        with open(a.bad_out, "w") as fh:
            fh.write("".join(p + "\n" for p in sorted(set([x[0] for x in bad] + damaged + differ))))
    sys.exit(1 if bad or damaged or differ or unchecked else 0)


if __name__ == "__main__":
    main()
