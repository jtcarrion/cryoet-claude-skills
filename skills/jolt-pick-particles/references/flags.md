# JOLT CLI flags used by this skill (verified)

<!-- TODO(jolt-preprint) -->
Taken from `jolt <cmd> --help` of the tested commit `cc5f4fe` (`scripts/versions.sh`). On any other version run
`jolt <cmd> -h` before submitting. Hidden per-stage radius flags exist; do not use them, use `--search_radius`.

| command | flags (defaults) |
|---|---|
| `jolt import` | `--warp_dir` (req), `--project_dir` (req), `--tomo_dims_xyz X,Y,Z` (req; tilt-stack pixels; X,Y = aligned image size, Z = thickness), `--xml_path DIR` (Warp XMLs, **and take the alignment from them**) xor `--xf_path PATTERN_{ts}` (alignment from `.xf`; default: the `.xf` beside each stack), `--warp_settings` (auto-detected), `--tiltstack_path` (`<warp_dir>/warp_tiltseries/tiltstack`; one `<TS>/` per series with `.st .xf .tlt`), `--picks_2d PATTERN_{ts}`, `--picks_frame raw\|aligned` (raw), `--fiducials none\|imod` (none; reads `<ts>.fid` + `<ts>.prexg`), `--ts`, `--overwrite` |
| `jolt detect_2d PROJECT` | `--radius` (req, tilt-stack px), `--top_k` (1200) xor `--threshold`, `--weights` (resnet16, or the project's fine-tuned model), `--seed` (0), `--ts`, `--devices 0,1\|cpu`, `--topaz_bin` (`$JOLT_TOPAZ_BIN`, then PATH), `--overwrite`, `--no_save_tilts`, `--work_dir` (`$TMPDIR`), `--keep_work`, `--dry_run` |
| `jolt finetune PROJECT` | `--labels_3d` xor `--labels_2d`, `--labels_frame warp\|teamtomo` (warp), `--warp_settings`, `--heldout_ts` (req), `--exclude_ts`, `--max_abs_angle` (40), `--model` (resnet16), `--units` (64; ignored for a .sav), `--radius` (3, label disc), `--num_particles`, `--num_particles_factor` (1.5), `--learning_rate` (2e-4), `--minibatch_size` (256), `--epoch_size` (1000), `--epochs` (12), `--select average\|best_auprc\|last` (average), `--seed`, `--devices`, `--overwrite`, `--dry_run` (build the training data only) |
| `jolt joint_optimize PROJECT` | `--freeze_alignments`, `--shift_reg` (0.001), `--point_reg` (0.0015), `--residual_threshold` (off), `--init_ba mlesac\|sinkhorn` (mlesac), `--search_radius` (12), `--ba_loss evidence\|nearest`, `--ba_sigma auto\|px`, `--ba_gamma` (0.7), `--iter` (1), `--fiducials anchor\|off`, `--fiducial_weight` (1.0), `--output_frame warp\|teamtomo` (warp), `--write_xml` (off), `--warp_settings`, `--ts`, `--gpus 0,1\|cpu`, `--n_jobs` (one per GPU), `--worker_threads` (1), `--output_dir` (`<project>/joint_optimize`), `--overwrite` |
| `jolt filter INPUT -o OUT` | `--min_fom`, `--max_residual`, `--min_detector_score`, `--tilt_series`, `--exclude_tilt_series`, `--dedup_radius` (0, px), `--border` (0, px), `--tomo_dims_xyz` (from jolt.yaml); writes `OUT` and the same name with `.json` (per-gate counts); nothing is removed unless a gate is given |

Outputs per series, `<project>/joint_optimize/<TS>/`: `<TS>_particles.star` (0-based corner-origin tomogram voxels
at the tilt-stack pixel size; `rlnMicrographName <TS>.tomostar`, `rlnAutopickFigureOfMerit`, `rlnJoltDetectorScore`,
`rlnJoltResidual`, `rlnJoltMatchedTilts`), `<TS>_particles.mod` (volume size in the header), `<TS>.xf` + `<TS>.tlt`
(refined, only if bundle adjustment succeeded), `run_status.json`; plus `summary.json` and `joint_optimize.log`.
`detect_2d/<TS>/<TS>_picks.star` + `<TS>_picks.mod` hold the 2D picks (raw-stack pixels).

Topaz itself runs from its own environment (Topaz 0.3.18, CUDA PyTorch from conda-forge); JOLT finds it through
`--topaz_bin` or `JOLT_TOPAZ_BIN`. `install_jolt.sh` builds it and sets `JOLT_TOPAZ_BIN` in its `activate.sh`.


With `--write_xml`: `<project>/joint_optimize/warp_xml/<TS>.xml`, copies of the Warp XMLs with the refined shifts, for every
series whose bundle adjustment succeeded and whose `.xf` is a pure rotation.

`--init_ba sinkhorn` gave similar numbers of true particles but many more false ones on JOLT's synthetic benchmark: keep
mlesac. A `diverged` status is common and not necessarily bad with sinkhorn; with mlesac, take it seriously.

DoG picker (tested commit `19bbac4`): `dogpick tilt STACKS --diameter A|--diameter_px PX` and `dogpick pyramid STACKS
--blob D|DMIN:DMAX --ring DIN/DOUT[:DOUTMAX]` (repeatable); both take `--out DIR`, `--apix`, `--top_k` (1200; 0 = all),
`--window_frac` (0.5), `--bright`. `--allow_positive` (tilt) keeps weaker picks; `--reject_edges` (pyramid) drops edges.
