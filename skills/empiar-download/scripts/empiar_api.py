#!/usr/bin/env python3
"""Summarise an EMPIAR entry from the EMPIAR REST API (and optionally its linked EMDB entries).

Saves <out_dir>/empiar_<id>_api_entry.json (+ <out_dir>/emdb/EMD-<n>.json with --emdb) and prints title, dates,
size, citation, cross-references and every imageset (directory, category, counts, pixel size, dims, details).
The API's dataset_size says "GB" but is GiB; its per-imageset segmentation lists can be incomplete - the FTP
manifest (empiar_manifest.py) is the source of truth for files. Stdlib only, Python 3.6+.
"""
import argparse, json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import empiar_common as ec  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entry", help="EMPIAR id, e.g. 10988 or EMPIAR-10988")
    ap.add_argument("out_dir", help="where to save the JSON (e.g. <project>/manifest)")
    ap.add_argument("--emdb", action="store_true", help="also summarise the linked EMDB entries")
    ec.add_common_args(ap)
    a = ap.parse_args()
    eid = ec.norm_id(a.entry)
    os.makedirs(a.out_dir, exist_ok=True)
    cdir = ec.entry_dir(a, eid)
    d = ec.get_json(ec.API % eid, cdir and os.path.join(cdir, "api_entry.json"), a)
    with open(os.path.join(a.out_dir, "empiar_%s_api_entry.json" % eid), "w") as fh:
        json.dump(d, fh, indent=1)
    e = d[list(d)[0]]
    print("EMPIAR-%s  %s" % (eid, e.get("title")))
    print("status %s | deposited %s | released %s | updated %s" % (
        e.get("status"), e.get("deposition_date"), e.get("release_date"), e.get("update_date")))
    print("dataset_size (API label says GB, value is GiB): %s | experiment_type %s | scale %s" % (
        e.get("dataset_size"), e.get("experiment_type"), e.get("scale")))
    print("authors: " + ", ".join(x["author"]["name"] for x in e.get("authors", [])))
    for c in e.get("citation", []):
        print("citation: %s | %s %s | doi %s | preprint=%s" % (
            c.get("title"), c.get("journal"), c.get("year"), c.get("doi"), c.get("preprint")))
    xr = e.get("cross_references") or []
    print("cross_references: " + (", ".join(xr) if xr else "none"))
    for i, s in enumerate(e.get("imagesets", [])):
        print("\n=== imageset %d: %s" % (i, s.get("name")))
        for k in ("directory", "category", "data_format", "num_images_or_tilt_series", "frames_per_image",
                  "voxel_type", "pixel_width", "pixel_height", "image_width", "image_height",
                  "micrographs_file_pattern", "picked_particles_file_pattern", "picked_particles_directory"):
            v = s.get(k)
            if v not in (None, "", []):
                print("  %-28s %s" % (k, v))
        if s.get("details"):
            print("  details: " + s["details"].replace("\n", " ").strip())
        segs = s.get("segmentations") or []
        if segs:
            print("  segmentations listed: %d (may be incomplete; trust the manifest), e.g. %s" % (
                len(segs), segs[0].get("file")))
    if a.emdb and xr:
        print("\n=== linked EMDB entries")
        for x in xr:
            if not x.upper().startswith("EMD-"):
                print("  %s (not EMDB, skipped)" % x)
                continue
            cache = cdir and os.path.join(cdir, "emdb", "%s.json" % x.upper())
            was_cached = bool(cache and os.path.isfile(cache))
            m = ec.get_json(ec.EMDB_API % x, cache, a)
            os.makedirs(os.path.join(a.out_dir, "emdb"), exist_ok=True)
            with open(os.path.join(a.out_dir, "emdb", "%s.json" % x.upper()), "w") as fh:
                json.dump(m, fh)
            sd = (m.get("structure_determination_list", {}).get("structure_determination") or [{}])[0]
            res = ""
            try:
                res = sd["image_processing"][0]["final_reconstruction"]["resolution"]["valueOf_"]
            except (KeyError, IndexError, TypeError):
                pass
            mp = m.get("map", {})
            print("  %s | %s | %s | res %s A | %s A/px | box %s" % (
                x, m.get("admin", {}).get("title", ""), sd.get("method", ""), res,
                mp.get("pixel_spacing", {}).get("x", {}).get("valueOf_", ""), mp.get("dimensions", {}).get("col", "")))
            if not was_cached:
                time.sleep(1)  # pace live EMDB calls


if __name__ == "__main__":
    main()
