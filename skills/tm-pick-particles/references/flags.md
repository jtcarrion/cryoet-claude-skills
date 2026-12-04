# WarpTools template-matching flags (checked against `--help` of a WarpTools 2.0.0 build)

The web API page lists fewer flags than recent builds accept. Always read `WarpTools ts_template_match --help` and
`WarpTools threshold_picks --help` of the installed build and drop any flag below that it does not list.

## ts_template_match
| flag | meaning / advice |
|---|---|
| `--settings`, `--input_processing`, `--output_processing`, `--input_data` | as for every ts_ command; point both processing flags at the PRIVATE TM folder |
| `--tomo_angpix` | pixel size of the reconstruction TM reads (`reconstruction/<ts>_<A>Apx.mrc` must exist; TM does not reconstruct) |
| `--template_path`, `--template_angpix` | template map (positive density) and its pixel size (else the header); rescaled to `--tomo_angpix` |
| `--template_diameter` | sphere mask diameter (A); also the default `--peak_distance` |
| `--template_flip` | mirror the template (X) - the other hand; output names get `_flipx`. An explicit mirrored file is clearer |
| `--symmetry` | point group of the template (C1, C7, D7, ...); reduces the search, not the sensitivity |
| `--subdivisions` | 2 = 15 deg, 3 = 7.5 deg (default), 4 = 3.75 deg (8x the cost per step) |
| `--peak_distance`, `--npeaks` | minimum peak separation (A) and peaks kept per tomogram (default 2000) |
| `--whiten` | spectral whitening of the tomogram; measure its effect on the positive control |
| `--check_hand N` | compares top peaks of template vs flipped template on N tomograms |
| `--reuse_results` | re-extract peaks from saved `_corr` volumes (needs them saved) |
| `--dont_normalize` | skip the division by the 68th percentile of |score| |
| `--tilt_range` | for flat, filament-like targets only |
| `--max_missing_tilts` *(build-dependent)* | zero positions not covered by enough tilts (default 2) |
| `--override_suffix` *(build-dependent)* | rename the peak STAR only - NOT the `_corr`/`_angleid` volumes |
| `--dont_save_corr`, `--dont_save_angles` *(build-dependent)* | save disk; but `cross_scores.py` and `--reuse_results` need the volumes |
| `--tophat`, `--optimize_poses*` *(build-dependent)* | peak enhancement / local pose refinement; test on the control before use |
| `--device_list`, `--perdevice`, `--task_dir` | GPUs, workers per GPU, task scratch |

Outputs in `<TMPROC>/matching/`:
- `<ts>_<A>Apx_<suffix>.star`: `rlnCoordinateX/Y/Z` **normalised 0-1**, `rlnAngleRot/Tilt/Psi`, `rlnMicrographName`,
  `rlnAutopickFigureOfMerit` (= score). `<suffix>` = `--override_suffix` or the template file stem.
- `<ts>_<A>Apx_<template file stem>[_flipx]_corr.mrc` and `_angleid.mrc`, named after the template **file**.

Score: correlation divided by the local SD of the tomogram, then by the 68th percentile of |score| in the central
half-volume (median ~0, robust SD ~1). Comparable between tomograms of one run, not between datasets or templates.

## threshold_picks
`--settings --input_processing <TMPROC> --in_suffix <suffix> --out_suffix <new> [--out_combined <file.star>]
[--minimum <score>] [--maximum <score>] [--top_series <n>] [--top_picks <n>]`
Writes `<ts>_<A>Apx_<new>.star` per series (and one combined STAR). Coordinates stay normalised.

## Export
`ts_export_particles --input_directory <TMPROC>/matching --input_pattern "*_<suffix>.star" --normalized_coords ...`
(or a combined STAR with `--input_star`). relion-refine's `export_particles.sbatch` passes `--normalized_coords` when
`NORMALIZED_COORDS=1` (then `COORDS_ANGPIX` is ignored by WarpTools but still required by the script: give the
tomogram pixel size).
