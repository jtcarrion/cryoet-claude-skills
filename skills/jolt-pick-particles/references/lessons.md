# JOLT picking: lessons as general rules (symptom -> check)

<!-- TODO(jolt-preprint) -->
Distilled from running JOLT and its research predecessor on in-cell tilt series. Each rule says what you will see
when it is broken and how to check. Dataset specifics are in `worked-example-empiar10499.md`.

## 2D detection (`jolt detect_2d`)

- **Pick on the RAW (unaligned) tilt stack, never on the aligned stack.** JOLT's premise is that the alignment is
  still free to refine; picks on aligned images have it baked in. Picks registered from aligned images need
  `jolt import --picks_frame aligned` and `joint_optimize --iter 1`. Symptom of a frame mix-up: no error, just 3D
  points that do not sit on density (`check_picks.py` frame test inconclusive).
- **Match the detector's training domain.** The Topaz-Tilt generalist weights expect raw tilts at 10 A/px. Get
  there by writing the tilt stacks at 10 A/px (Fourier cropping, as WarpTools does when it writes the alignment
  stack at `--angpix 10`); never rescale the model or `--radius` instead. Check: the pixel size `jolt import`
  records in `jolt.yaml` (the job body refuses other pixel sizes with these weights unless told otherwise).
- **Topaz input must be normalized.** Topaz never standardizes images itself; JOLT runs `topaz preprocess -s 1
  --sample 10` (GMM normalization, no downsampling) before extraction. Raw tilts in counts (mean ~tens) put a
  pretrained network out of domain: extraction gives far too few picks, and fine-tuning on such images collapses
  within a few steps (loss exactly 0, every pixel positive). If you feed your own images or picks, standardize
  them first ((x - mean) / sd at least).
- **Do not denoise for Topaz.** Topaz's denoiser was trained on single-particle micrographs; on in-cell tilts it
  makes smooth blobs that the picker takes for particles. Pick counts across preprocessing variants measure distance
  from the model's training domain, not quality.
- **Keep 2D detection generous.** A particle that was not picked on enough tilts can never be triangulated. The
  2D stage is high-recall by design (top 1200 per tilt is many times the true count); 3D consistency supplies
  precision. Do not tighten `--top_k` / `--threshold` to "clean up" 2D picks.
- **Radius = non-maximum-suppression distance in tilt-stack pixels**, about the radius of the smallest particle you
  want; two picks are never closer. The generalist weights were evaluated at `--radius 8` (80 A at 10 A/px) for
  ribosome-sized particles. Larger radii merge neighbors in crowded cytoplasm; much smaller radii add duplicates.
- **Seed Topaz** (`--seed`): its preprocessing fits a mixture model on a random pixel subset, and unseeded runs
  pick a noticeably different set. Same seed + same version = same picks.
- **Check that Topaz really uses the GPU.** A CPU-only PyTorch in the Topaz env prints "Falling back to CPU" and
  is ~10x slower; results agree, the wall time does not. `install_jolt.sh` prints `cuda build` for the env.

## 3D (`jolt joint_optimize`)

- **Small search radii can return zero particles.** MLESAC's inlier sigma is a fixed 4 px (not a CLI flag) while
  the outlier area grows with the search radius R; for R below ~6 px even a perfect match scores below the
  likelihood gate, so every candidate is rejected. Symptom: `run_status.json` `mlesac.stage_counts.
  n_candidates_after_likelihood_gate = 0` (`jolt_status.py` flags it). Keep R >= ~8 px (default 12). R is how far
  a pick can be off, not the particle size: ~120 A at 10 A/px; at other pixel sizes keep about 120 A (untested).
- **Bundle adjustment in released JOLT is fixed and on by default.** The research code had a tilt-order bug with
  descending stacks that made bundle adjustment discard almost all particles, so old runs switched it off. In
  released JOLT, do not switch it off by habit; check `ba.status` (ok / diverged / shift_runaway) per series.
- **`--iter` > 1 only for badly aligned series.** Extra passes re-initialize from the refined alignment; they help
  when per-tilt errors are several pixels and drift slightly on well-aligned data.
- **`--n_jobs` = tilt series processed at once.** Default one per GPU; several per GPU is usually fine (each process
  is small) - watch GPU memory and give the job >= n_jobs + 2 CPUs.

## Selection

- **The figure of merit is not a universal quality ranking.** On crowded in-cell data the old composite FOM ranked
  true vs false 3D points no better than chance, while local density contrast in the tomogram separated them well.
  Released JOLT redefined the FOM on the matched residual and documents `--min_fom 0.4` as a near-lossless clean-up,
  but on new data check before cutting, and do not use it on DoG picks (it removed 16-51% of the known particles found;
  `dog-picker.md`): run `check_picks.py` (contrast) and compare how many particles each FOM cut
  removes (`jolt_status.py --fom 0.4,0.5`). Prefer a contrast cut (`check_picks.py --write --max-cz -2
  --drop-gold`) when the FOM does not track contrast.
- **Gold beads look like the best particles to a contrast filter.** Drop points whose core is gold-dark
  (`--drop-gold`) and, if beads are many, mask them out of the tomogram review.
- **Score a pick set honestly.** Always give raw counts next to a recall ("1,460 / 1,883 within 50 A, from N
  picks"), and a shifted-position control (the same picks moved off the particles) so "beyond chance" is explicit.
  Recall against a published subset is incomplete ground truth: precision against it is a lower bound, and higher
  recall did not always give the better map.
- **The final test is a map.** Refine the set (relion-refine) and compare with a random-pose control and an external
  map; randomly oriented particles already average to a blob with a respectable correlation, and a `--firstiter_cc`
  first iteration scores well from template imprint alone. Judge after several iterations.

## Hand-off

- **Coordinates are tilt-stack pixels**: pass `--coords_angpix <tilt-stack pixel size>` to `ts_export_particles`.
- **Export from the processing folder whose alignment the particles belong to.** Particles from the refined JOLT
  alignment do not line up with tomograms from the original alignment (a refined alignment can move the whole
  tomogram by several voxels), and vice versa.
- **`.mod` models need the volume size in the header.** A model built from points alone takes its size from the
  points' bounding box and 3dmod maps it onto the wrong grid. JOLT's `<TS>_particles.mod` already carries the
  volume size; restamp any model you build yourself (`imodtrans -n <nx,ny,nz>`).
