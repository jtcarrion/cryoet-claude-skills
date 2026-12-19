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

## 2D pickers compared on this data

JOLT `cc5f4fe` (the installed `13c32f7` changes only `jolt finetune`; a repeat on one series gave the same result), DoG picker `19bbac4`, series 00254-00256, 1,265 published particles, found within 50 A. Shifted control:
1-23. One A100: under 5 min for Topaz + JOLT; DoG took about 10 s on CPU before JOLT.

| 2D picks | all: found / picks | FOM >= 0.4 | contrast z <= -2, gold dropped |
|---|---|---|---|
| Topaz-Tilt generalist, `RADIUS=8` | 932 / 3,571 | 926 / 2,885 | 932 / 2,362 |
| DoG tilt, 150 A | 574 / 1,768 | 326 / 670 | 573 / 1,349 |
| DoG tilt, 200 A | 278 / 645 | 162 / 334 | 278 / 588 |
| DoG tilt, 250 A (true diameter) | 67 / 203 | 33 / 119 | not run |
| DoG pyramid, 150-300 A | 571 / 3,199 | 481 / 1,793 | 569 / 1,731 |

- Topaz found the most. For DoG the smaller kernel found far more than the true diameter; compare Topaz with DoG at its
  best size (150 A), not at the true diameter.
- The Topaz-Tilt weights never saw these three series, but they were trained on others from this dataset. On a new dataset
  or particle their lead may be smaller.
- FOM >= 0.4 is nearly free for Topaz and expensive for DoG. The contrast cut lost at most 2 known particles with
  either picker and removed more of the other picks.
- The frame test was `FRAME OK` for every run. Three series from one dataset: use this to choose what to try first.
- **Warp hand-off**: with `WRITE_XML=1`, `jolt_to_warp.sbatch` processed only the 3 finished series of a 65-series project;
  CTF resolution was unchanged, picks stayed on density, and 2,883 of 2,885 particles were exported centered.
