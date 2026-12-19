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


_APX = re.compile(r"_\d+\.\d+Apx.*$")


def ts_of(name):
    """Series name from a path or STAR name: basename without extension(s) and without a Warp '_<A>Apx...' tail.
    Never cut at the first underscore: real series names contain underscores (e.g. 11082023_Krios_Position_5)."""
    b = os.path.basename(str(name))
    for ext in (".tomostar", ".mrcs", ".mrc", ".st", ".xml", ".star", ".rec"):
        if b.endswith(ext): b = b[: -len(ext)]
    return _APX.sub("", b)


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


def gold_positions(tmproc, ts, apx, sd=8.0, max_voxels=3e8):
    """Very dense blobs (gold) in a BRIGHT tomogram: > sd SD after a 1-voxel blur -> centroids (x, y, z voxels)."""
    m = mrcfile.mmap(tomo_path(tmproc, ts, apx), permissive=True).data
    k = 1
    while m.size / k ** 3 > max_voxels: k += 1          # bin large tomograms (fine pixel sizes) to bound RAM
    d = np.asarray(m[::k, ::k, ::k], dtype=np.float32)
    b = gaussian_filter(d, 1.0); z = (b - np.median(b)) / b.std(); lab, n = label(z > sd)
    return np.array(center_of_mass(z > sd, lab, range(1, n + 1)))[:, ::-1].reshape(-1, 3) * k if n else np.zeros((0, 3))


def near(a, ref, r_vox):
    if not len(a) or ref is None or not len(ref): return np.zeros(len(a), bool)
    return cKDTree(ref).query(a)[0] <= r_vox


def series_with(tmproc, apx, runs):
    s = set()
    for r in runs:
        for f in glob.glob(os.path.join(tmproc, "matching", f"*_{apx:.2f}Apx_{r}.star")):
            s.add(re.sub(rf"_{apx:.2f}Apx_{re.escape(r)}\.star$", "", os.path.basename(f)))
    return sorted(s)


class RegionMask:
    """A compartment mask (e.g. nucleoplasm) looked up in PHYSICAL coordinates, so it may sit on another grid
    (other pixel size, same physical extent) than the tomogram. flip_z: the mask is Z-mirrored relative to the
    tomogram frame (e.g. a portal/IMOD-frame mask on Warp tomograms). pattern: path with {ts}."""

    def __init__(self, pattern, flip_z=False, threshold=0.5):
        self.pattern, self.flip_z, self.thr, self.cache = pattern, flip_z, threshold, {}

    def get(self, ts):
        if ts not in self.cache:
            f = self.pattern.format(ts=ts)
            if not os.path.exists(f): self.cache[ts] = None
            else:
                m = mrcfile.open(f, permissive=True); self.cache[ts] = (np.asarray(m.data) > self.thr, float(m.voxel_size.x))
        return self.cache[ts]

    def inside(self, ts, xyz_vox, apx, tomo_dims_xyz):
        """bool per position (x, y, z voxels at apx); None if no mask for this series."""
        g = self.get(ts)
        if g is None: return None
        m, mapx = g; nz, ny, nx = m.shape
        p = np.asarray(xyz_vox, float).reshape(-1, 3) * apx              # Angstrom, tomogram frame
        if self.flip_z: p[:, 2] = tomo_dims_xyz[2] * apx - p[:, 2]
        if not mapx or mapx <= 0 or abs(nx * mapx - tomo_dims_xyz[0] * apx) > 0.05 * nx * mapx:
            mapx = tomo_dims_xyz[0] * apx / nx                           # header pixel size missing/wrong: use extent
        i = np.floor(p / mapx).astype(int)
        ok = (i >= 0).all(1) & (i[:, 0] < nx) & (i[:, 1] < ny) & (i[:, 2] < nz)
        out = np.zeros(len(p), bool); out[ok] = m[i[ok, 2], i[ok, 1], i[ok, 0]]
        return out

    def fraction(self, ts):
        g = self.get(ts)
        return None if g is None else float(g[0].mean())


def shifted(ref, dims, shift_A, apx, rng):
    """Reference positions moved by a random vector of length shift_A (A) each, kept inside the volume:
    a chance level that keeps the reference's own spatial distribution (crowding, compartments)."""
    v = rng.normal(size=ref.shape); v /= np.linalg.norm(v, axis=1, keepdims=True)
    return np.clip(ref + v * shift_A / apx, 0, dims - 1)
