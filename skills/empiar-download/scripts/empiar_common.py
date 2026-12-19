#!/usr/bin/env python3
"""empiar_common.py -- shared helpers for the empiar-download scripts (stdlib only, Python 3.6+). Not a CLI.

Cache-first access to EBI, so repeated exploration does not hammer the archive (EBI refuses bursts):
  <cache>/EMPIAR-<id>/api_entry.json, emdb/EMD-<n>.json, ftp_manifest.tsv, files/<path>, headers/<path>.hdr
The cache dir comes from --cache, else $EMPIAR_CACHE_DIR, else the config key EMPIAR_CACHE_DIR, else none.
--offline (or EMPIAR_OFFLINE=1) never touches the network: anything not cached is an error that names the file.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "_lib"))

API = "https://www.ebi.ac.uk/empiar/api/entry/%s/"
EMDB_API = "https://www.ebi.ac.uk/emdb/api/entry/%s"
FTP_HOST = "ftp.ebi.ac.uk"
FTP_ROOT = "/empiar/world_availability/%s"
FTP_URL = "ftp://ftp.ebi.ac.uk/empiar/world_availability/%s/"
RSYNC_URL = "rsync://ftp.ebi.ac.uk/empiar/world_availability/%s/"
UA = {"User-Agent": "cryoet-skills-empiar-download/1.0"}


def norm_id(x):
    x = str(x).strip().upper()
    for p in ("EMPIAR-", "EMPIAR"):
        if x.startswith(p):
            x = x[len(p):]
    if not x.isdigit():
        sys.exit("not an EMPIAR id: %r" % x)
    return x


def add_common_args(ap):
    ap.add_argument("--cache", help="cache dir (default $EMPIAR_CACHE_DIR or config EMPIAR_CACHE_DIR)")
    ap.add_argument("--offline", action="store_true", help="never use the network; read only from the cache")


def cache_root(args):
    if getattr(args, "cache", None):
        return args.cache
    if os.environ.get("EMPIAR_CACHE_DIR"):
        return os.environ["EMPIAR_CACHE_DIR"]
    try:
        import cryoet_config as cc
        return cc.load().get("EMPIAR_CACHE_DIR", "") or None
    except BaseException:  # no config is fine here: the cache is optional
        return None


def is_offline(args):
    return bool(getattr(args, "offline", False)) or os.environ.get("EMPIAR_OFFLINE") == "1"


def entry_dir(args, eid, *sub):
    root = cache_root(args)
    if not root:
        return None
    d = os.path.join(root, "EMPIAR-%s" % eid, *sub)
    return d


def need_network(args, what):
    if is_offline(args):
        sys.exit("offline mode: %s is not in the cache (%s)" % (what, cache_root(args) or "no cache dir set"))


def get_json(url, cache_file=None, args=None, tries=4):
    """Cached JSON GET with retries; EBI endpoints fail transiently."""
    if cache_file and os.path.isfile(cache_file):
        with open(cache_file) as fh:
            return json.load(fh)
    need_network(args, url)
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
            if cache_file:
                os.makedirs(os.path.dirname(cache_file), exist_ok=True)
                with open(cache_file, "w") as fh:
                    json.dump(data, fh, indent=1)
            return data
        except Exception as ex:  # retry any transient failure, report the last one
            last = ex
            time.sleep(10 * (i + 1))
    sys.exit("%s failed after %d tries: %s" % (url, tries, last))


def read_manifest(path):
    rows = []
    with open(path) as fh:
        for ln in fh:
            if not ln.strip() or ln.startswith("path\t"):
                continue
            p, b = ln.rstrip("\n").split("\t")[:2]
            rows.append((p, int(b)))
    return rows


def curl_batch(items, timeout=1800):
    """items: (url, out_path, byte_range_or_None). One curl process for all (connection reuse, no burst)."""
    if not items:
        return 0
    if not shutil.which("curl"):
        sys.exit("curl not found on PATH")
    fd, cfg = tempfile.mkstemp(suffix=".curlcfg")
    with os.fdopen(fd, "w") as fh:
        for url, out, rng in items:
            fh.write('url = "%s"\noutput = "%s"\n' % (url, out))
            if rng:
                fh.write('range = "%s"\n' % rng)
    try:
        return subprocess.call(["curl", "-s", "--retry", "5", "--create-dirs", "-m", str(timeout), "-K", cfg])
    finally:
        os.unlink(cfg)
