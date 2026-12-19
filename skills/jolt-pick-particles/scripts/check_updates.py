#!/usr/bin/env python3
"""Compare the installed JOLT and DoG picker with the version this skill was tested with and the newest public code.

Run it before every JOLT or DoG run and show the user the result. It only reads: it never installs or updates anything.
  check_updates.py [--offline] [--json]
Config keys used: JOLT_ENV (its folder holds VERSION, written by install_jolt.sh), JOLT_REPO, DOGPICK_BIN.
Verdicts: CURRENT (newest public code), BEHIND (newer commits exist: they are listed; ask the user), DIFFERENT (the
installed commit is not in the public history), UNKNOWN (installed commit not recorded), OFFLINE (GitHub not reachable:
say so and continue), NOT INSTALLED. Exit 0 always, except for a usage error. Stdlib only, Python 3.6+.
"""
import argparse, json, os, re, shlex, subprocess, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "_lib"))


def shell_vars(path):
    out = {}
    with open(path) as fh:
        for ln in fh:
            m = re.match(r'^([A-Z_]+)=(.*)$', ln.strip())
            if m:
                v = shlex.split(m.group(2), comments=True)
                out[m.group(1)] = v[0] if v else ""
    return out


def version_file(folder):
    """commit= line of a VERSION file written by this skill's installers"""
    p = os.path.join(folder, "VERSION")
    if os.path.isfile(p):
        with open(p) as fh:
            for ln in fh:
                if ln.startswith("commit="):
                    return ln.split("=", 1)[1].strip()
    return ""


def pip_commit(python, dist):
    """commit recorded by pip for an install from a git URL"""
    code = ("import json; from importlib.metadata import distribution as d; "
            "print(json.loads(d(%r).read_text('direct_url.json'))['vcs_info']['commit_id'])" % dist)
    try:
        r = subprocess.run([python, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           universal_newlines=True, timeout=60)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def jolt_installed(cfg):
    if cfg.get("JOLT_ENABLED") != "yes":
        return None, ""
    env = cfg.get("JOLT_ENV", "")
    if os.path.isfile(env):
        c = version_file(os.path.dirname(env))
        if c:
            return c, "VERSION file"
    m = re.match(r"^(conda|venv):(.+)$", env)
    if m and os.path.isdir(m.group(2)):
        c = pip_commit(os.path.join(m.group(2), "bin", "python"), "jolt-cryoet")
        if c:
            return c, "pip record"
    repo = cfg.get("JOLT_REPO", "")
    if repo and os.path.isdir(repo):
        r = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           universal_newlines=True)
        if r.returncode == 0:
            return r.stdout.strip(), "source folder; may differ from what is installed"
    return "", ""


def dog_installed(cfg):
    b = cfg.get("DOGPICK_BIN", "")
    if not b or not os.path.isfile(b):
        return None, ""
    c = version_file(os.path.dirname(os.path.dirname(os.path.dirname(b))))
    if c:
        return c, "VERSION file"
    c = pip_commit(os.path.join(os.path.dirname(b), "python"), "dogpick")
    return c, "pip record" if c else ""


def api(path):
    req = urllib.request.Request("https://api.github.com/repos/" + path,
                                 headers={"User-Agent": "cryoet-skills", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def compare(url, installed, tested, offline):
    slug = re.sub(r"^https://github.com/|\.git$", "", url)
    out = {"installed": installed, "tested": tested, "latest": "", "new_commits": []}
    if installed is None:
        out["verdict"] = "NOT INSTALLED"
    if not offline:
        try:
            out["latest"] = api(slug + "/commits/main")["sha"]
        except Exception as ex:  # no internet, proxy, API rate limit: never block the run
            out["error"] = "%s: %s" % (type(ex).__name__, ex)
    if "verdict" in out:
        return out
    if not installed:
        out["verdict"] = "UNKNOWN"
    elif not out["latest"]:
        out["verdict"] = "OFFLINE"
    elif out["latest"] == installed:
        out["verdict"] = "CURRENT"
    else:
        try:
            d = api("%s/compare/%s...%s" % (slug, installed, out["latest"]))
            out["verdict"] = "BEHIND" if d.get("status") == "ahead" else "DIFFERENT"
            out["n_new"] = d.get("ahead_by", 0)
            out["new_commits"] = ["%s %s %s" % (c["sha"][:7], c["commit"]["committer"]["date"][:10],
                                                c["commit"]["message"].split("\n")[0]) for c in d.get("commits", [])]
        except Exception as ex:
            out["verdict"] = "DIFFERENT"
            out["error"] = "%s: %s" % (type(ex).__name__, ex)
        out["compare_url"] = "https://github.com/%s/compare/%s...main" % (slug, installed)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true", help="do not contact GitHub")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    import cryoet_config
    cfg = cryoet_config.load()
    v = shell_vars(os.path.join(HERE, "versions.sh"))
    res = {}
    for name, (inst, how), key in (("JOLT", jolt_installed(cfg), "JOLT"), ("DoG picker", dog_installed(cfg), "DOGPICK")):
        res[name] = compare(v[key + "_REPO_URL"], inst, v[key + "_TESTED_COMMIT"], a.offline)
        res[name]["installed_from"] = how
    if a.json:
        print(json.dumps(res, indent=1))
        return
    for name, r in res.items():
        print("%s: %s" % (name, r["verdict"]))
        print("  installed %s%s" % ((r["installed"] or "-")[:7], " (%s)" % r["installed_from"] if r["installed_from"] else ""))
        print("  tested with this skill %s | newest public %s" % (r["tested"][:7], r["latest"][:7] or "not checked"))
        if r["installed"] and r["installed"] != r["tested"]:
            print("  note: the installed version is not the one this skill was tested with")
        if r["latest"] and r["latest"] != r["tested"]:
            print("  note: the newest public code is not yet tested with this skill")
        for c in r["new_commits"][-15:]:
            print("    + " + c)
        if r["verdict"] in ("BEHIND", "DIFFERENT"):
            print("  details: %s" % r.get("compare_url", ""))
            print("  ASK the user: keep the installed version, or install the newer one in a NEW folder (never update in place)?")
        if r.get("error"):
            print("  could not check GitHub (%s); continue with the installed version" % r["error"][:120])


if __name__ == "__main__":
    main()
