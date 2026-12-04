"""Shared helpers for the tm-pick-particles scoring scripts (numpy, scipy, mrcfile)."""
import glob, os, re
import numpy as np, mrcfile
from scipy.ndimage import gaussian_filter, label, center_of_mass
from scipy.spatial import cKDTree


def read_star(path):
    """-> (column index dict, rows) of the last loop in a STAR file (stdlib parsing, no pandas)."""
    cols, rows = [], []
    for l in open(path):
        s = l.strip()
        if s.startswith("loop_"): cols, rows = [], []
        elif s.startswith("_rln") or s.startswith("_wrp"): cols.append(s.split()[0])
        elif s and not s.startswith(("data_", "#", "_")): rows.append(s.split())
    return {c: i for i, c in enumerate(cols)}, rows


def ts_of(name):
    return os.path.basename(name).split(".")[0].split("_")[0]


def coords_by_ts(path, angpix_in, angpix_out):
    """STAR of absolute coordinates (pixel size angpix_in) -> {ts: Nx3 array in angpix_out voxels}."""
    i, rows = read_star(path); out = {}
    for r in rows:
        out.setdefault(ts_of(r[i["_rlnMicrographName"]]), []).append([float(r[i[f"_rlnCoordinate{q}"]]) for q in "XYZ"])
    return {k: np.array(v) * angpix_in / angpix_out for k, v in out.items()}


def tomo_path(tmproc, ts, apx):
    return os.path.join(tmproc, "reconstruction", f"{ts}_{apx:.2f}Apx.mrc")


def tomo_dims(tmproc, ts, apx):
    with mrcfile.open(tomo_path(tmproc, ts, apx), permissive=True, header_only=True) as m:
        return np.array([int(m.header.nx), int(m.header.ny), int(m.header.nz)], float)


def tm_peaks(tmproc, ts, apx, run):
    """Warp TM STAR -> (xyz in tomogram voxels, scores), sorted by score (descending). None if absent."""
    f = os.path.join(tmproc, "matching", f"{ts}_{apx:.2f}Apx_{run}.star")
    if not os.path.exists(f): return None
    i, rows = read_star(f); dims = tomo_dims(tmproc, ts, apx)
    xyz = np.array([[float(r[i[f"_rlnCoordinate{q}"]]) for q in "XYZ"] for r in rows]).reshape(-1, 3) * dims
    sc = np.array([float(r[i["_rlnAutopickFigureOfMerit"]]) for r in rows]); o = np.argsort(-sc)
    return xyz[o], sc[o]


def corr_volume(tmproc, ts, apx, run):
    f = os.path.join(tmproc, "matching", f"{ts}_{apx:.2f}Apx_{run}_corr.mrc")
    return mrcfile.mmap(f, permissive=True).data if os.path.exists(f) else None


def gold_positions(tmproc, ts, apx, sd=8.0):
    """Very dense blobs (gold) in a BRIGHT tomogram: > sd SD after a 1-voxel blur -> centroids (x, y, z voxels)."""
    d = mrcfile.mmap(tomo_path(tmproc, ts, apx), permissive=True).data.astype(np.float32)
    b = gaussian_filter(d, 1.0); z = (b - np.median(b)) / b.std(); lab, n = label(z > sd)
    return np.array(center_of_mass(z > sd, lab, range(1, n + 1)))[:, ::-1].reshape(-1, 3) if n else np.zeros((0, 3))


def near(a, ref, r_vox):
    if not len(a) or ref is None or not len(ref): return np.zeros(len(a), bool)
    return cKDTree(ref).query(a)[0] <= r_vox


def series_with(tmproc, apx, runs):
    s = set()
    for r in runs:
        for f in glob.glob(os.path.join(tmproc, "matching", f"*_{apx:.2f}Apx_{r}.star")):
            s.add(re.sub(rf"_{apx:.2f}Apx_{re.escape(r)}\.star$", "", os.path.basename(f)))
    return sorted(s)
