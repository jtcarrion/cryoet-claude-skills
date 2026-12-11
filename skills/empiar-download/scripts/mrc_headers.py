#!/usr/bin/env python3
"""Read the 1 KB MRC header of remote EMPIAR files by FTP byte range (no full download) and tabulate them.

Matches full manifest paths against --include regexes (.mrc .rec .st .mrcs .map .ali). Columns: path, bytes, nx,
ny, nz, mode, apix (cella/mx), extended-header bytes, min/max/mean, origin, flags:
  apix_suspect   header pixel size 0 or 1 (common in deposited tomograms and label volumes): take the pixel size
                 from the API/README/mdoc instead
  size_mismatch  bytes != 1024 + ext + nx*ny*nz*bytes_per_voxel (wrong header, packed/compressed data)
Stdlib only, Python 3.6+.
"""
import argparse, os, re, shutil, struct, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import empiar_common as ec  # noqa: E402

BPV = {0: 1, 1: 2, 2: 4, 6: 2, 12: 2, 101: 0.5}


def parse(h, size):
    nx, ny, nz, mode = struct.unpack("<4i", h[:16])
    mx = struct.unpack("<i", h[28:32])[0]
    cx = struct.unpack("<f", h[40:44])[0]
    dmin, dmax, dmean = struct.unpack("<3f", h[76:88])
    nsym = struct.unpack("<i", h[92:96])[0]
    org = struct.unpack("<3f", h[196:208])
    apix = cx / mx if mx else 0.0
    flags = []
    if apix < 0.01 or abs(apix - 1.0) < 1e-3:
        flags.append("apix_suspect")
    bpv = BPV.get(mode)
    if bpv is None or abs(1024 + nsym + nx * ny * nz * bpv - size) > 1:
        flags.append("size_mismatch")
    return [nx, ny, nz, mode, "%.4f" % apix, nsym, "%.2f" % dmin, "%.2f" % dmax, "%.2f" % dmean,
            "%.1f,%.1f,%.1f" % org, ",".join(flags)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entry")
    ap.add_argument("manifest")
    ap.add_argument("out_tsv")
    ap.add_argument("--include", action="append", required=True, help="regex on the manifest path (repeatable)")
    ap.add_argument("--max", type=int, default=40, help="read at most this many headers (default 40)")
    ec.add_common_args(ap)
    a = ap.parse_args()
    eid = ec.norm_id(a.entry)
    inc = [re.compile(x) for x in a.include]
    rows = [(p, b) for p, b in ec.read_manifest(a.manifest)
            if any(r.search(p) for r in inc) and re.search(r"\.(mrc|rec|st|mrcs|map|ali)$", p, re.I)]
    if not rows:
        sys.exit("no MRC-like files matched")
    if len(rows) > a.max:
        print("%d matches, reading the first %d (raise --max for more)" % (len(rows), a.max))
        rows = rows[:a.max]
    hdir = ec.entry_dir(a, eid, "headers")
    tmp = tempfile.mkdtemp()
    local, fetch = {}, []
    for i, (p, _) in enumerate(rows):
        c = hdir and os.path.join(hdir, p + ".hdr")
        if c and os.path.isfile(c):
            local[p] = c
        else:
            local[p] = os.path.join(tmp, "h%05d" % i)
            fetch.append((ec.FTP_URL % eid + p, local[p], "0-1023"))
    if fetch:
        ec.need_network(a, "%d headers (e.g. %s)" % (len(fetch), fetch[0][0]))
        ec.curl_batch(fetch, timeout=900)
    with open(a.out_tsv, "w") as fo:
        fo.write("path\tbytes\tnx\tny\tnz\tmode\tapix\text_bytes\tmin\tmax\tmean\torigin\tflags\n")
        for p, b in rows:
            f = local[p]
            if not os.path.isfile(f) or os.path.getsize(f) < 1024:
                fo.write("%s\t%d%s\tFETCH_FAILED\n" % (p, b, "\t" * 10))
                continue
            with open(f, "rb") as fh:
                h = fh.read(1024)
            fo.write("\t".join([p, str(b)] + [str(x) for x in parse(h, b)]) + "\n")
            if hdir and f.startswith(tmp):
                os.makedirs(os.path.dirname(os.path.join(hdir, p + ".hdr")), exist_ok=True)
                shutil.copy(f, os.path.join(hdir, p + ".hdr"))
    shutil.rmtree(tmp, ignore_errors=True)
    with open(a.out_tsv) as fh:
        for ln in fh:
            c = ln.rstrip("\n").split("\t")
            print("%-55s %s x %s x %s mode=%s apix=%s ext=%s %s" % (c[0][-55:], c[2], c[3], c[4], c[5], c[6], c[7], c[12]))


if __name__ == "__main__":
    main()
