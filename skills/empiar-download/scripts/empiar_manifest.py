#!/usr/bin/env python3
"""List every file of an EMPIAR entry with its exact size (anonymous FTP) and summarize by folder and extension.

Writes <out.tsv> with columns path (relative to world_availability/<id>/) and bytes. EBI's FTP server supports
neither MLSD nor OPTS MLST, so classic unix LIST lines are parsed; symlinks are reported and skipped; a dropped
connection is reopened (3 tries per directory). ~1 min per ~1,000 files. With a cache dir the manifest is reused.
Stdlib only, Python 3.6+.
"""
import argparse, collections, ftplib, os, re, shutil, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import empiar_common as ec  # noqa: E402


def crawl(eid):
    root = ec.FTP_ROOT % eid
    state = {"ftp": None}

    def connect():
        f = ftplib.FTP(ec.FTP_HOST, timeout=120)
        f.login()
        state["ftp"] = f

    def listdir(d):
        for attempt in range(3):
            try:
                if state["ftp"] is None:
                    connect()
                lines = []
                state["ftp"].retrlines("LIST %s" % d, lines.append)
                return lines
            except (ftplib.error_temp, EOFError, OSError):
                state["ftp"] = None
                time.sleep(5 * (attempt + 1))
        sys.exit("could not list %s on %s" % (d, ec.FTP_HOST))

    rows, links = [], []

    def walk(d):
        for ln in listdir(d):
            parts = ln.split(None, 8)
            if len(parts) < 9 or parts[8] in (".", ".."):
                continue
            perm, size, name = parts[0], parts[4], parts[8]
            p = "%s/%s" % (d, name)
            if perm.startswith("d"):
                walk(p)
            elif perm.startswith("l"):
                links.append(p[len(root) + 1:])
            else:
                rows.append((p[len(root) + 1:], int(size)))

    walk(root)
    try:
        state["ftp"].quit()
    except Exception:
        pass
    if not rows:
        sys.exit("no files under %s (wrong id, or not public yet?)" % root)
    if links:
        print("skipped %d symlinks, e.g. %s" % (len(links), links[0]))
    return sorted(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entry", help="EMPIAR id")
    ap.add_argument("out_tsv", help="manifest to write, e.g. <project>/manifest/ftp_manifest.tsv")
    ec.add_common_args(ap)
    a = ap.parse_args()
    eid = ec.norm_id(a.entry)
    cdir = ec.entry_dir(a, eid)
    cached = cdir and os.path.join(cdir, "ftp_manifest.tsv")
    if cached and os.path.isfile(cached):
        print("(manifest from cache %s)" % cached)
        rows = ec.read_manifest(cached)
    else:
        ec.need_network(a, "ftp_manifest.tsv for EMPIAR-%s" % eid)
        rows = crawl(eid)
    os.makedirs(os.path.dirname(os.path.abspath(a.out_tsv)), exist_ok=True)
    with open(a.out_tsv, "w") as fh:
        fh.write("path\tbytes\n")
        fh.write("".join("%s\t%d\n" % r for r in rows))
    if cached and not os.path.isfile(cached):
        os.makedirs(cdir, exist_ok=True)
        shutil.copy(a.out_tsv, cached)
    tot = sum(b for _, b in rows)
    print("%d files, %d bytes = %.2f GB (10^9) = %.2f GiB -> %s" % (len(rows), tot, tot / 1e9, tot / 2.0**30, a.out_tsv))
    agg = collections.OrderedDict()
    for p, b in rows:
        d, _, f = p.rpartition("/")
        m = re.search(r"(\.[A-Za-z0-9]+)$", f)
        k = (d or ".", m.group(1).lower() if m else "(none)")
        n, s = agg.get(k, (0, 0))
        agg[k] = (n + 1, s + b)
    print("\n%-55s %-8s %6s %10s" % ("directory", "ext", "files", "GB"))
    for (d, e), (n, s) in sorted(agg.items()):
        print("%-55s %-8s %6d %10.3f" % (d, e, n, s / 1e9))


if __name__ == "__main__":
    main()
