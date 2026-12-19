#!/usr/bin/env python3
"""make_templates.py - the template set for one TM target: the template, its mirror, and two NULL templates.

  "$CRYOET_PYTHON" make_templates.py --map emd_XXXXX.map --name groel --outdir <TMPROC>/../templates \
      [--angpix A] [--invert] [--shape-lp 40] [--cyl D,H]

Writes (each map on the source grid; Warp rescales with --template_angpix, which this prints):
  <name>.mrc               the template (float32, positive density)
  <name>_mirror.mrc        Z-mirrored copy = the other hand (explicit file: clearer than --template_flip naming)
  <name>_shape.mrc         NULL 1: Fourier low-pass (raised-cosine edge, zero beyond 1/shape-lp) to --shape-lp A (envelope and cavities kept, molecular detail lost)
  <name>_cyl.mrc           NULL 2: featureless solid cylinder (diameter, height from the map's envelope or --cyl D,H)
  <name>_templates.json    pixel size, Warp-mask volumes, envelope size, suggested --template_diameter
Why nulls: a TM score means nothing on its own. A peak is evidence for the target only if the template scores
clearly above BOTH nulls at the same position (cross_scores.py) and the target's peaks outnumber the nulls' peaks.
Warp masks the template at 20 % of its maximum (dilated 1 px): the map must have POSITIVE density for the molecule
(EMDB maps do; --invert for a dark-density map). This script refuses a map whose densest voxels are negative.
"""
import argparse, json, os, sys
import numpy as np, mrcfile

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--map", required=True); ap.add_argument("--name", required=True); ap.add_argument("--outdir", required=True)
ap.add_argument("--angpix", type=float, help="override the header pixel size (A)")
ap.add_argument("--invert", action="store_true", help="multiply by -1 first (dark-density map)")
ap.add_argument("--shape-lp", type=float, default=40.0, help="low-pass (A) of the shape-only null (default 40)")
ap.add_argument("--cyl", help="cylinder null as D,H in A (default: from the envelope)")
ap.add_argument("--lowpass", type=float, help="low-pass the template itself to this resolution (A) before use")
a = ap.parse_args()
os.makedirs(a.outdir, exist_ok=True)
m = mrcfile.open(a.map, permissive=True); v = m.data.astype(np.float64); apx = a.angpix or float(m.voxel_size.x)
if v.ndim != 3 or len(set(v.shape)) != 1: sys.exit(f"need a cubic 3D map, got {v.shape}")
if a.invert: v = -v
if abs(v.min()) > v.max(): sys.exit("densest voxels are negative: dark-density map? pass --invert if so")
n = v.shape[0]

def w(fn, x):
    p = os.path.join(a.outdir, fn)
    with mrcfile.new(p, overwrite=True) as o: o.set_data(x.astype(np.float32)); o.voxel_size = apx
    return p

def warp_mask_vol(x):
    return float((x > 0.2 * x.max()).sum() * apx ** 3)

def lowpass(x, res_A, width_A=None):
    """Fourier low-pass with a raised-cosine edge: full amplitude to 1/(res_A*1.25), zero beyond 1/res_A.
    (A Gaussian with sigma = res/(2 pi) is NOT a res-A filter: it keeps ~60 % amplitude at 1/res.)"""
    f = np.fft.fftn(x); k = [np.fft.fftfreq(s, d=apx) for s in x.shape]
    kk = np.sqrt(k[0][:, None, None] ** 2 + k[1][None, :, None] ** 2 + k[2][None, None, :] ** 2)
    hi, lo = 1.0 / res_A, 1.0 / (res_A * 1.25)
    filt = np.where(kk <= lo, 1.0, np.where(kk >= hi, 0.0, 0.5 * (1 + np.cos(np.pi * (kk - lo) / (hi - lo)))))
    return np.real(np.fft.ifftn(f * filt))


if a.lowpass: v = lowpass(v, a.lowpass); v[v < 0] = 0          # optional pre-filter of the TEMPLATE itself
w(f"{a.name}.mrc", v); w(f"{a.name}_mirror.mrc", v[::-1].copy())
shape = np.clip(lowpass(v, a.shape_lp), 0, None); w(f"{a.name}_shape.mrc", shape)
# envelope: Warp's template mask (> 20 % of max); extent along its principal axes (2-98th percentile)
env = v > 0.2 * v.max()   # the same mask Warp applies to the template
p = np.argwhere(env).astype(float) * apx; p -= p.mean(0)
ev, evec = np.linalg.eigh(np.cov(p.T)); ext = [float(np.subtract(*np.percentile(p @ evec[:, k], [98, 2]))) for k in range(3)]
k = int(np.argmax([abs(ev[i] - np.mean(np.delete(ev, i))) for i in range(3)]))  # unique axis
H = ext[k]; D = float(np.mean([ext[j] for j in range(3) if j != k]))
if a.cyl: D, H = (float(x) for x in a.cyl.split(","))
c = (np.arange(n) - n / 2 + 0.5) * apx; zz, yy, xx = np.meshgrid(c, c, c, indexing="ij")
def edge(d, wd=12.0): return np.where(d <= 0, 1.0, np.where(d < wd, 0.5 * (1 + np.cos(np.pi * d / wd)), 0.0))
cyl = edge(np.hypot(xx, yy) - D / 2) * edge(np.abs(zz) - H / 2) * float(v[v > 0.2 * v.max()].mean())
w(f"{a.name}_cyl.mrc", cyl)
diam = float(np.ceil(1.15 * np.hypot(D, H) / np.sqrt(2) / 10.0) * 10)  # mask sphere with ~15 % margin
info = dict(source=os.path.abspath(a.map), angpix=apx, shape_filter="fourier raised-cosine", template_lowpass_A=a.lowpass, box=n, inverted=a.invert, envelope_D_A=round(D, 1), envelope_H_A=round(H, 1),
            suggested_template_diameter_A=diam, shape_lp_A=a.shape_lp,
            warp_mask_volume_A3={k2: warp_mask_vol(x) for k2, x in [("template", v), ("shape", shape), ("cyl", cyl)]})
json.dump(info, open(os.path.join(a.outdir, f"{a.name}_templates.json"), "w"), indent=1)
print(f"{a.name}: {n}^3 at {apx:.3f} A/px; envelope D {D:.0f} x H {H:.0f} A -> --template_angpix {apx:.3f} --template_diameter {diam:.0f}")
for k2, x in info["warp_mask_volume_A3"].items(): print(f"  Warp-mask volume {k2:8s} {x:.3g} A^3")
env_vol = np.pi / 4 * D * D * H
if info["warp_mask_volume_A3"]["template"] < 0.25 * env_vol:
    print(f"  WARNING: Warp's 20 %-of-max mask covers only {info['warp_mask_volume_A3']['template'] / env_vol:.0%} of the envelope "
          f"(sparse/peaky map, e.g. DNA- or detergent-dominated, or a high-resolution map): Warp will match a few hot spots. "
          f"Re-run with --lowpass <resolution near the tomogram's, e.g. 2-3 x tomogram A/px>.")
print(f"  wrote {a.name}.mrc, {a.name}_mirror.mrc, {a.name}_shape.mrc (lp {a.shape_lp:g} A), {a.name}_cyl.mrc in {a.outdir}")
