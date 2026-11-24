# JOLT CLI flags used by this skill (verified)

<!-- TODO(jolt-preprint) -->
Checked against the source of JOLT `main` (a613f61) and `jolt <cmd> -h` of v0.0.1_beta (4ee871c). The flag sets of
`import`, `detect_2d`, `joint_optimize` and `filter` are **identical** in both; main adds only `finetune` changes
(out of scope here) and seeds Topaz preprocessing with numpy only (beta also seeded `random` and `torch`), so the
same `--seed` can give slightly different 2D picks between the two versions. On any other version run
`jolt <cmd> -h` before submitting.

| command | flags (defaults) |
|---|---|
| `jolt import` | `--warp_dir` (req), `--project_dir` (req), `--tomo_dims_xyz X,Y,Z` (req; tilt-stack pixels; X,Y = aligned image size, Z = thickness), `--xml_path` (`<warp_dir>/warp_tiltseries`), `--tiltstack_path` (`<warp_dir>/warp_tiltseries/tiltstack`; one `<TS>/` per series with `.st .xf .tlt`), `--picks_2d PATTERN_{ts}`, `--picks_frame raw\|aligned` (raw), `--fiducials none\|imod` (none; reads `<ts>.fid` + `<ts>.prexg`), `--ts`, `--overwrite` |
| `jolt detect_2d PROJECT` | `--radius` (req, tilt-stack px), `--top_k` (1200) xor `--threshold`, `--weights` (resnet16, or the project's fine-tuned model), `--seed` (0), `--ts`, `--devices 0,1\|cpu`, `--topaz_bin` (`$JOLT_TOPAZ_BIN`, then PATH), `--overwrite`, `--no_save_tilts`, `--work_dir` (`$TMPDIR`), `--keep_work`, `--dry_run` |
| `jolt joint_optimize PROJECT` | `--freeze_alignments`, `--shift_reg` (0.001), `--point_reg` (0.0015), `--residual_threshold` (off), `--mlesac_search_radius` (12), `--match_distance` (12), `--ba_loss evidence\|nearest`, `--ba_sigma auto\|px`, `--ba_gamma` (0.7), `--fom_search_radius` (10), `--iter` (1), `--fiducials anchor\|off`, `--fiducial_weight` (1.0), `--output_frame warp\|teamtomo` (warp), `--ts`, `--gpus 0,1\|cpu`, `--n_jobs` (one per GPU), `--worker_threads` (1), `--output_dir` (`<project>/joint_optimize`), `--overwrite` |
| `jolt filter INPUT -o OUT` | `--min_fom`, `--max_residual`, `--min_detector_score`, `--tilt_series`, `--exclude_tilt_series`, `--dedup_radius` (0, px), `--border` (0, px), `--tomo_dims_xyz` (from jolt.yaml); writes `OUT` and the same name with `.json` (per-gate counts); nothing is removed unless a gate is given |

Outputs per series, `<project>/joint_optimize/<TS>/`: `<TS>_particles.star` (0-based corner-origin tomogram voxels
at the tilt-stack pixel size; `rlnMicrographName <TS>.tomostar`, `rlnAutopickFigureOfMerit`, `rlnJoltDetectorScore`,
`rlnJoltResidual`, `rlnJoltMatchedTilts`), `<TS>_particles.mod` (volume size in the header), `<TS>.xf` + `<TS>.tlt`
(refined, only if bundle adjustment succeeded), `run_status.json`; plus `summary.json` and `joint_optimize.log`.
`detect_2d/<TS>/<TS>_picks.star` + `<TS>_picks.mod` hold the 2D picks (raw-stack pixels).

Topaz itself runs from its own environment (Topaz 0.3.18, CUDA PyTorch from conda-forge); JOLT finds it through
`--topaz_bin` or `JOLT_TOPAZ_BIN`. `install_jolt.sh` builds it and sets `JOLT_TOPAZ_BIN` in its `activate.sh`.


**JOLT >= bc79f4d (PR #13):** `jolt import` and `jolt joint_optimize` accept `--warp_settings <tilt-series .settings>` (the file passed to `ts_reconstruct` / `ts_export_particles`); its Tomo dimensions and pixel size set the warp-frame center. Default: auto-detected in `--warp_dir`. `finetune` has its own `--warp_settings` for `--labels_frame warp`. Pass it via `WARP_SETTINGS=`.
