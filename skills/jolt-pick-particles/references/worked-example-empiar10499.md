# Worked example: EMPIAR-10499 (M. pneumoniae ribosomes, chloramphenicol-treated)

<!-- TODO(jolt-preprint) -->
Public data: EMPIAR-10499 tilt series (65 series, 41 tilts, dose-symmetric +/-60 deg, 1.7 A/px raw); reference map
EMD-11650; published particle set EMPIAR-11843. Weights: Topaz-Tilt generalist, Zenodo 10.5281/zenodo.24144234.
Outline of one run, light on numbers.

- **Upstream.** warptools-preprocess with fiducial alignment; the alignment stacks (`tiltstack/<TS>/<TS>.st`, `.xf`,
  `.tlt`) written at 10 A/px, which is exactly the generalist weights' input domain. Tomograms reconstructed at
  10 A/px: 652 x 630 x 340 voxels, which is `--tomo_dims_xyz`.
- **Picking.** `jolt import`, then `jolt detect_2d --weights topaz_tilt_generalist_v2_ep20.sav --radius 8 --top_k
  1200 --seed 0` (1,200 picks on each of 41 tilts per series: deliberately many more than the true count), then
  `jolt joint_optimize` (Warp frame, bundle adjustment on).
- **Published benchmark** (Zenodo README, 5 held-out series): 3D recall within 50 A of the published particles
  0.775 (1,460 / 1,883); within 100 A 0.933. Shifted-position control at 50 A: ~0.01-0.02. The same weights on
  E. coli (EMPIAR-11983) 0.525 (3,601 / 6,854) and Chlamydomonas (CZI DS-10301) 0.661 (308 / 466) at 50 A.
- **Frame check.** `check_picks.py` on a few tomograms: picks as written sat clearly on density, Z- and Y-mirrored
  copies at background - the expected result for `--output_frame warp`. Research-era outputs of the same pipeline
  showed the opposite (only the Z mirror on density) and needed `z -> NZ - z` before export.
- **Selection.** On this crowded cytoplasm the old FOM did not rank particles; local contrast did. Choose the cut
  from the counts each option keeps (`jolt_status.py --fom`, `check_picks.py --write`), then refine.
- **Precision against the published set is a lower bound**: many picks are real ribosomes that are not in the
  published subset, and a set with higher recall against it did not always give the better map.
- **Hand.** RELION maps refined from Warp exports of this dataset came out mirrored relative to EMD-11650 although
  the particles were placed correctly; flip before comparing (relion-refine).
