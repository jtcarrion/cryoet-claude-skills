---
name: jolt-pick-particles
description: Pick 3D particles in cryo-ET tilt series with JOLT (2D picks on the raw tilt images from Topaz or the DoG picker -> joint 3D particle positions + refined per-tilt alignment) on a WarpTools project - install and update check (public installers; the user decides on new versions), choosing the 2D picker (pretrained Topaz-Tilt weights, or DoG tilt / pyramid on CPU without training), fine-tuning Topaz on the user's own labeled tilt images (jolt finetune: label checks, training, held-out comparison), import / detect / joint_optimize / filter as Slurm or local jobs, per-series status, a sanity check on the tomograms (density contrast vs random and mirrored positions, which catches a mirrored frame), recall/precision against reference coordinates with raw counts, contrast and gold filters, and the hand-off of a particle STAR to relion-refine and of JOLT's refined alignment straight into Warp (--write_xml). Use this whenever the user wants to pick particles, find particles in their tomograms, says they have no coordinates, mentions JOLT, Topaz-Tilt, fine-tuning or training Topaz on tilt images, a DoG or blob picker, pyramid search, asks whether their picks look right or mirrored, how many particles to keep, or whether to use JOLT's refined alignment - even if they only say "I don't have coordinates" or "pick ribosomes".
---

# JOLT: raw-tilt 2D picks -> 3D particles + refined alignment -> checked particle STAR

<!-- TODO(jolt-preprint) -->
JOLT (https://github.com/jtcarrion/jolt, docs https://jtcarrion.github.io/jolt/, GPL-3.0, pre-release 0.0.x) picks
particles in 2D on every RAW (unaligned) tilt image with Topaz (or takes picks from the DoG picker), finds the 3D positions consistent across tilts
(MLESAC), and refines the particle positions together with the per-tilt shifts (bundle adjustment). It reads a
WarpTools project and writes per-series 3D particle STARs in the frame of Warp's tomograms plus a refined IMOD
alignment. This skill installs or checks JOLT, runs the four steps as jobs with the pretrained **Topaz-Tilt
generalist** weights (Zenodo 10.5281/zenodo.24144234, trained on ribosomes), with weights fine-tuned on the user's own labels
(`references/finetuning.md`), or with the **DoG
picker** (`references/dog-picker.md`), shows the user
what each selection keeps, sanity-checks the picks on the tomograms, and hands a particle set to relion-refine. The
user decides thresholds and whether to adopt JOLT's alignment; the scripts only measure and report. Never modify the
JOLT code base; read its source (`$JOLT_REPO`) to answer questions about it.

## Setup check (do this first)

> **No shell or restricted permissions?** Read `~/.config/cryoet-skills/config.sh` (or `$CRYOET_SKILLS_CONFIG`)
> directly and apply the same checks to its keys (`JOLT_ENABLED` not `yes` or `JOLT_ENV` empty = not installed:
> stop as described below). Say the live check was not run, then keep going: give the exact commands with named
> placeholders for values you could not read. Never stop at a prose promise ("I'll check ...").

```bash
S="${CLAUDE_SKILL_DIR}"
source "$S/scripts/_lib/cryoet_config.sh" || echo "no config: run the cryoet-workflow skill's setup first, then stop"
cryoet_require CRYOET_PYTHON
cryoet_have jolt || echo "JOLT NOT ENABLED/INSTALLED"
( cryoet_activate jolt && jolt --version && echo "topaz: ${JOLT_TOPAZ_BIN:-$(command -v topaz)}" )
[ -n "${JOLT_WEIGHTS:-}" ] && [ -f "$JOLT_WEIGHTS" ] || echo "Topaz-Tilt weights missing (JOLT_WEIGHTS)"
[ -x "${DOGPICK_BIN:-}" ] && "$DOGPICK_BIN" --version || echo "DoG picker not installed (optional, DOGPICK_BIN)"
python3 "$S/scripts/check_updates.py"                                      # installed vs tested vs newest public code
cryoet_have warp || echo "WarpTools not configured (needed upstream and for export)"
[ -n "${SITE_NOTES_FILE:-}" ] && cat "$SITE_NOTES_FILE"                     # site rules - obey them
```
- **No config**: hand off to `cryoet-workflow` setup; do not guess partitions or env paths.
- **JOLT not enabled / not installed** (`cryoet_have jolt` fails or activation finds no `jolt`): say so and **stop
  the picking**. Offer the public installer, show its plan, and run it only if the user agrees - as a CPU job, never
  on a login node (the conda solve is heavy and needs internet):
  ```bash
  "$S/scripts/install_jolt.sh" --prefix <DIR> [--ref <commit>|main] [--cuda <driver CUDA, e.g. 12.4>] --dry-run
  cryoet_submit cpu 0 03:00:00 "$S/scripts/install_jolt.sh" --prefix <DIR> --cuda <ver>
  ```
  It clones github.com/jtcarrion/jolt at `--ref` (default: the tested commit; records it), builds the env from the repo's
  `environment.yml` (mamba or conda), installs JOLT non-editable, builds Topaz 0.3.18 in its own CUDA env, downloads
  `topaz_tilt_generalist_v2_ep20.sav` (md5-checked), writes `VERSION` and `activate.sh`, and prints the config lines
  (`JOLT_ENABLED="yes"`, `JOLT_ENV=<DIR>/activate.sh`, `JOLT_WEIGHTS`, `JOLT_REPO`) for the user to add. Otherwise:
  ask the user for a coordinate STAR from another picker (template matching, crYOLO, a published set) with its pixel
  size and tomogram frame - `check_picks.py` still works on it.
- **Weights missing**: `install_jolt.sh --prefix <same DIR>` resumes and only downloads them; or download from
  https://zenodo.org/records/24144234 and set `JOLT_WEIGHTS`. Do not fall back silently to Topaz's zero-shot
  `resnet16` (much lower recall in tilt images); use it only if the user asks.
- **DoG picker missing** and the user wants it: `install_dogpick.sh` (CPU job, minutes; `references/dog-picker.md`).
- **Update check, before every new run.** `check_updates.py` compares the installed JOLT and DoG picker with the commits
  tested with this skill and with the newest public code. It never changes anything. On `BEHIND`: show the user the
  listed commits, say whether the newest code has been tested with this skill, and **ask**: keep the installed version
  or install the newer one? Wait for the answer; do not recommend one as already decided. Install into a NEW `--prefix` (`--ref main` or a commit), never over an
  existing one, so running projects keep theirs. One version per project: do not switch in the middle, and re-run
  `import` if a project does move. `OFFLINE` or no shell: say the check was not done and continue.
- The scripts were tested with the commits in `scripts/versions.sh`. They stop with a message when the installed JOLT
  lacks an option you ask for (for example `--write_xml`).
- Name trap: the package is `jolt-cryoet`. Never `pip install jolt`: that is an unrelated project.
- Helpers: `jolt_status.py` is stdlib (any python3); `check_picks.py` needs numpy + mrcfile (`"$CRYOET_PYTHON"`, or
  the JOLT env's python, which has both).

## Inputs / Outputs (handoff)

| artifact | path pattern | produced / consumed | by |
|---|---|---|---|
| Warp project (tilt-series XMLs, settings) | `<warp>/warp_tiltseries/*.xml` | consumed | warptools-preprocess (`stages.warptools-preprocess.warp_project`) |
| alignment arm: raw tilt stacks + IMOD alignment | `<warp>/<processing>/tiltstack/<TS>/<TS>.{st,xf,tlt}` (stack at 10 A/px for the generalist weights) | consumed | warptools-preprocess (`arms`, `default_arm`) |
| tomograms of the same arm, tilt-stack pixel size | `<warp>/<processing>/reconstruction/<TS>_<A>Apx.mrc` | consumed (dims, sanity check) | warptools-preprocess (`tomograms`) |
| Topaz-Tilt weights | `$JOLT_WEIGHTS` | consumed | `install_jolt.sh` / Zenodo |
| JOLT project + 2D picks | `<JPROJ>/jolt.yaml`, `detect_2d/<TS>/<TS>_picks.{star,mod}` (Topaz) or `dog_picks/<TS>/<TS>_picks.star` (DoG) | produced | this skill (import, detect / dog) |
| 3D particles per series (Warp frame, tilt-stack px) | `<JPROJ>/joint_optimize/<TS>/<TS>_particles.{star,mod}`, `run_status.json`, `summary.json` | produced | this skill (optimize) |
| selected particle set | `<JPROJ>/particles_<tag>.star` (+ `.json` counts) or `check_picks.py --write` output | produced -> consumed | this skill -> relion-refine (`ts_export_particles --coords_angpix <tilt-stack A/px>`), tomodrgn-run, m-refine |
| refined alignment (optional) | `<JPROJ>/joint_optimize/<TS>/<TS>.{xf,tlt}` | produced -> consumed | this skill -> warptools-preprocess `--method import --alignment-angpix <tilt-stack A/px>` (new arm) |
| refined alignment in Warp's format (`WRITE_XML=1`) | `<JPROJ>/joint_optimize/warp_xml/<TS>.xml`, then `reconstruction/` | produced -> consumed | this skill (`jolt_to_warp.sbatch`) -> relion-refine (`INPROC=`) |
| QC numbers | `check_picks.py --json`, `jolt_status.py --json` | produced | this skill |

Project record (`<PROJECT>/cryoet_project.json`, if the project has one): read the Warp project, arms and tomograms
with `"$CRYOET_PYTHON" "$S/scripts/_lib/project_state.py" get <PROJECT> stages.warptools-preprocess`.
`submit_jolt.sh --project <PROJECT>` records `stages.jolt-pick-particles.{status,jolt_project,log_dir,jobs.<step>}`
and each job records `steps.<step> = done|failed`. After the user chooses a set, record it:
```bash
P="$S/scripts/_lib/project_state.py"
"$CRYOET_PYTHON" "$P" add <PROJECT> particle_sets '{"name":"jolt_<tag>","star":"<abs star>","coords_angpix":10,"frame":"warp","n_particles":<n>,"source":"jolt-pick-particles","parent":"<arm>","weights":"topaz_tilt_generalist_v2_ep20","jolt_commit":"<commit>"}'
"$CRYOET_PYTHON" "$P" set <PROJECT> stages.jolt-pick-particles.refined_alignment '{"dir":"<JPROJ>/joint_optimize","alignment_angpix":10,"source_arm":"<arm>"}'
"$CRYOET_PYTHON" "$P" add <PROJECT> decisions '{"what":"JOLT alignment","choice":"keep|adopt:<arm>","evidence":"..."}'
```
Tell the user: weights + JOLT commit, tilt-stack pixel size, job ids and logs, particles per series and in total,
what each cut keeps (raw counts), the frame-test verdict, and the next stage.

## Always ask (never default silently)

1. **Which alignment arm and series.** JOLT refines shifts, not tilt angles or axis: start from the best existing
   alignment. Run 2-3 series first (`TS=a,b,c`) before the whole dataset.
2. **2D picker**: Topaz-Tilt weights (recommended for ribosome-like particles at 10 A/px) or DoG `tilt` / `pyramid`.
   Give the table in `references/dog-picker.md` and a recommendation; never switch silently.
   **Particle size** -> Topaz `RADIUS` (tilt-stack px, about the particle radius; benchmarked at 8 px = 80 A for
   ribosome-sized particles) or DoG `DIAMETER` (A; compare 0.6x, 0.8x, 1x), and `--diameter-A` for `check_picks.py`.
3. **Compute**: GPUs and walltime for detect and optimize (minutes per series per GPU; scale with series count),
   and that the jobs may be submitted.
4. **Selection** (after the run): which cut to apply - show the counts first (gates below).
5. **Alignment**: keep the original or adopt JOLT's refined alignment as a new arm (gate below).

## Procedure

1. **Inputs.** From the record or the user: the Warp processing dir of the arm (holds `tiltstack/<TS>/` with `.st`,
   `.xf`, `.tlt`; if the `.xf` live elsewhere, e.g. after an import, pass `TILTSTACK_PATH=` to a dir of
   `<TS>/<TS>.{st,xf,tlt}`), the tilt-stack pixel size (`header <TS>.st` or the alignment step's `--angpix`), and
   the tomogram size at that pixel size (`TOMO_REF=<a tomogram of this arm at that pixel size>` reads it from the
   header; or `TOMO_DIMS=X,Y,Z`). For the generalist weights the stack must be at **10 A/px**: if it is not, ask
   warptools-preprocess to write the alignment stacks at `--angpix 10` (the job refuses otherwise unless
   `ALLOW_ANGPIX=1`, which gives out-of-domain picks).
2. **Plan and submit** (show `--dry-run` output first; submit only after the user agrees):
   ```bash
   "$S/scripts/submit_jolt.sh" all --gpus 1 --project <PROJECT> --dry-run \
       JPROJ=<dir>/jolt_<arm> WARP_DIR=<warp processing dir> TOMO_REF=<tomogram.mrc> \
       WARP_SETTINGS=<warp>/warp_tiltseries.settings RADIUS=8 TOP_K=1200 SEED=0 TS=<a,b,c> MIN_FOM=0.4
   ```
   **DoG instead of Topaz**: replace `RADIUS=8` by `PICKER=dog DOG_MODE=tilt DIAMETER=<A>` (or `DOG_MODE=pyramid
   BLOB=<DMIN:DMAX>` / `RING=<DIN/DOUT>`), leave `MIN_FOM` out, and look at the 2D picks first (`submit_jolt.sh dog ...`,
   then `show_2d_picks.py` next to its shifted control; a full pick budget is not evidence of quality, noise fills it). `WRITE_XML=1` also writes the refined alignment for Warp (step 7; recommended, cheap).
   `SEARCH_RADIUS` (default 12 px) describes how far a pick can be off, not the particle size: keep 12 at 10 A/px.
   `WARP_SETTINGS` sets the warp-frame tomogram size from WarpTools' own settings.
   `all` = import (CPU) -> detect_2d (GPU) -> joint_optimize (GPU) -> filter (CPU), chained with `afterok`; each step
   alone with `dog|import|detect|optimize|filter` (`--after <jobid>` to chain by hand). `--gpus N` uses N GPUs per
   GPU step; joint_optimize runs `N_JOBS` series at once (default one per GPU; `JOBS_PER_GPU=4..9` is usually fine
   on large GPUs - watch memory) and the job gets `N_JOBS + 2` CPUs. With `SCHEDULER=none`, `all` runs one local
   background job that does the steps in order and stops at the first failure. Logs: `<JPROJ>/logs/`. Every step
   exits with jolt's own code. Record the job ids, then return: do not poll the queue; check later with
   `squeue -j <ids>` or the log tail when the user asks.
3. **Status** (after optimize): `python3 "$S/scripts/jolt_status.py" <JPROJ> --fom 0.4,0.5` - per series: 2D picks,
   MLESAC candidates after the likelihood gate, 3D points, particles, bundle-adjustment status, pick sigma, refined
   `.xf` written, output frame, largest tilt shift change, and particles kept at each FOM cut. It lists series that
   need attention (exit 1): errors, BA diverged / shift_runaway, 0 particles, no refined `.xf`.
4. **Sanity check on the tomograms (gate, always before export):**
   ```bash
   "$CRYOET_PYTHON" "$S/scripts/check_picks.py" --star <JPROJ>/joint_optimize/*/*_particles.star \
       --coords-angpix <tilt-stack A/px> --tomo-dir <arm>/reconstruction --tomo-pattern '{ts}_*.mrc' \
       --diameter-A <D> --max-tomos 5 [--ref <reference.star> --ref-angpix <A>] --json <JPROJ>/check_picks.json
   ```
   Use tomograms of the SAME arm (and alignment) as the picks. Verdicts: `FRAME OK` (picks clearly darker than random
   and than every mirrored copy), `MIRRORED` (a mirrored copy wins: wrong frame - see General rules), `INCONCLUSIVE`
   (nothing beats random: wrong tomogram/pixel size/diameter, bright-protein tomograms -> `--protein-bright`, or bad
   picks). With a reference set (published coordinates, a few hand-picked series): recall and precision within 50
   and 100 A with RAW counts and a shifted control. Do not export on MIRRORED or INCONCLUSIVE.
5. **Selection (gate).** Show the user, side by side: total particles; kept at FOM 0.4 / 0.5 (`jolt_status.py
   --fom`); kept by a contrast cut (`check_picks.py ... --write <JPROJ>/particles_cz-2.star --max-cz -2
   --drop-gold`, all series - prints kept / total, edge and gold counts); with a reference, recall/precision for
   each candidate (re-run step 4 with `--star <candidate>`). FOM cuts via `submit_jolt.sh filter JPROJ=..
   MIN_FOM=<x> [DEDUP=<px>] [BORDER=<px>]` (CPU, seconds; per-gate counts in the `.json`). Let the user choose;
   record the chosen set (`particle_sets`).
   **Gold: a FOM cut does not remove gold.** Gold beads score high (1,183 picks passed FOM >= 0.4 in a 65-series
   run). **Default candidate for Topaz picks** = FOM >= 0.4 THEN gold removed: run `check_picks.py --star <fom set> ... --write
   <JPROJ>/particles_fom0.4_nogold.star --max-cz 1e9 --drop-gold` (`--max-cz 1e9` = no contrast cut, gold only;
   points outside the volume are dropped too). Report how many gold-like points were removed. Skip only for
   gold-free samples (lamellae without beads) and say so.
   **Default candidate for DoG picks** = contrast cut with gold removed, NO FOM cut: in our test FOM >= 0.4 removed
   16-51% of the known particles found from DoG picks (under 1% with Topaz), the contrast cut at most 2 particles.
6. **Hand-off to relion-refine.** `ts_export_particles --input_star <set> --coords_angpix <tilt-stack A/px>` from the
   processing folder whose alignment the particles belong to (see the alignment gate), then refinement. The map is
   the real test of a pick set: compare with a random-pose control and an external reference (relion-refine).
7. **Alignment (gate, optional).** Default: keep the original alignment (export from the original arm; exact if
   `max_shift_px` is ~0 or `FREEZE=1` was used). To test JOLT's refined alignment, run with `WRITE_XML=1` and then:
   ```bash
   cryoet_submit gpu 1 06:00:00 "$S/scripts/jolt_to_warp.sbatch" JPROJ=<JPROJ> WARP_SETTINGS=<warp>/warp_tiltseries.settings \
       ANGPIX=<A> CTF_ARGS="<the project's ts_ctf options>" RECON_ARGS="<the project's ts_reconstruct options>"
   ```
   It runs `ts_ctf` and `ts_reconstruct` inside `joint_optimize/warp_xml/`; the original project is not changed. Then
   re-run `check_picks.py` on these tomograms and export with relion-refine: `INPROC=<JPROJ>/joint_optimize/warp_xml
   SERIES=<the finished series> TOMOSTAR_DIR=<warp>/tomostar`. **Always name the series** (`--input_data`): without it
   Warp also processes every series that has no JOLT XML, unaligned, and reports success. Export the same particles
   from both alignments and compare refined maps on one mask. Adopt only on evidence; record the decision. The older
   `.xf`/`.tlt` import route and local alignments: `references/frames-and-alignment.md`.

## Fine-tuning Topaz ("fine-tune on my data")

Follow `references/finetuning.md`. In short, and in this order:
1. **Ask**: which particle; what labels exist (3D or 2D, how many series, how complete, which pixel size, frame and
   alignment); has the generalist been tried? If it has not and the particle is ribosome-like, propose that first. Warn
   that a few sparse labels can make picking worse.
2. **Import** the project (`submit_jolt.sh import`), then **check the labels**: `submit_jolt.sh finetune ... BUILD_ONLY=1`
   and `show_2d_picks.py --check-labels` on `finetune/labels/`. **On `STOP`, do not train**: show the user why and fix the labels.
3. **Train**: `submit_jolt.sh finetune JPROJ= LABELS_3D=|LABELS_2D= HELDOUT_TS= MODEL=generalist|resnet16` (1 GPU, about an
   hour; ask first). Leave the other settings at their defaults. A "note:" about a Topaz pixel miscount is expected: the
   step cancels a known Topaz 0.3.18 bug. Never answer "raise --num_particles" by guessing a number (`finetuning.md`, section 4).
4. **Compare** with the starting model on the held-out series, through JOLT, in separate projects with the same settings
   and raw counts. Keep the starting model unless the new one clearly wins.
5. **Use** the weights explicitly (`WEIGHTS=<path>` or `WEIGHTS=finetuned`) and record the choice in `decisions`.

## Decision gates (summary)

| gate | show the user | rule |
|---|---|---|
| version | `check_updates.py` verdict + new commits | the user decides; new versions go into a new folder |
| 2D picker | Topaz or DoG tilt / pyramid, with a recommendation | the user chooses; never a silent switch |
| weights (Topaz) | weights file + md5, tilt-stack pixel size | generalist as is first; fine-tuned weights only if they beat the starting model on held-out series; 10 A/px raw tilts |
| detection | `RADIUS`, `TOP_K`/`THRESHOLD`, 2D picks per series | keep 2D generous (top 1200/tilt); do not tighten to "clean" 2D picks |
| frame | `check_picks.py` verdict + per-series medians | export only on FRAME OK |
| selection | counts kept by each FOM / contrast cut, gold removed (+ recall/precision with raw counts if a reference exists) | user chooses; never auto-select; gold dropped unless the sample has none |
| alignment | per-series shift changes; refined-map comparison of both arms | keep unless the comparison favors JOLT's |

## General rules (symptom -> check)

- **Frame.** Released JOLT writes the Warp frame by default (`--output_frame warp`): no mirror on Warp tomograms.
  `--output_frame teamtomo` (TeamTomo / rotated IMOD / CZI portal frame) is Z-mirrored on Warp tomograms. Outputs
  of the research-era pipeline (`BA_residual_filtered_3d.star`) need `z -> NZ - z` on Warp tomograms. Applying a
  mirror twice (or forgetting one) gives no error, only junk maps. A map that is mirrored against a published map is a
  separate question, decided after refinement. Check: `check_picks.py` frame test (`MIRRORED:
  mirror_z ...`); `run_status.json` `output_frame.name`.
- **Pixel sizes.** Coordinates are 0-based tilt-stack voxels; `--coords_angpix` = tilt-stack pixel size, not the
  tomogram's if those differ. Wrong value -> particles scaled about the origin (frame test inconclusive).
- **Same alignment for particles and tomograms.** A refined alignment can move the whole tomogram by voxels; export
  from the folder whose alignment the particles belong to.
- **Zero particles** in a series with plenty of 2D picks: MLESAC likelihood gate passed 0 candidates
  (`SEARCH_RADIUS` below ~6 px, with its fixed 4 px inlier sigma) - keep the default 12. A whole run near
  zero: wrong `--tomo_dims_xyz`, wrong pixel size, or picks on the aligned stack registered as raw.
- **Bundle adjustment** is fixed in released JOLT; leave it on. `ba.status` diverged / shift_runaway -> inspect the
  named tilts; `--iter 3` helps on badly aligned series, `FREEZE=1` keeps the input alignment.
- **FOM vs contrast.** Always tell the user: on crowded in-cell data a FOM cut may not track particle quality; local
  density contrast usually does. In our picker test the contrast cut lost fewer known particles than FOM >= 0.4 and
  removed more of the rest, with both pickers. Show what each cut keeps before choosing (`references/lessons.md`).
- **Report raw counts** with every recall/precision (matched / labeled, number of picks, shifted control, beyond
  chance). Recall against a published subset is a lower bound on precision; the refined map decides.
- **Topaz domain.** Raw, unaligned tilts at the weights' pixel size, GMM-normalized by JOLT; no denoising; seeded.
  A CPU-only Topaz env is ~10x slower (detect log says "Falling back to CPU").
- **Disk**: detect keeps no preprocessed tilts unless `KEEP_TILTS=1`; scratch goes to `SCRATCH_ROOT` and is removed.
- **Rows of the refined `.xf` follow the stack order** in released JOLT; check first/last `.tlt` lines against the
  stack before `ts_import_alignments` (research-era outputs were in ascending tilt order).
- **`.mod` files**: JOLT's carry the volume size; restamp models you build yourself (`imodtrans -n nx,ny,nz`).

## References
- `references/lessons.md` - the hard-won rules in detail (2D detection, 3D, selection, hand-off).
- `references/frames-and-alignment.md` - coordinate frames, the mirror check, adopting the refined alignment.
- `references/finetuning.md` - fine-tuning Topaz with `jolt finetune`: when, labels, settings, comparison, symptoms.
- `references/dog-picker.md` - DoG tilt / pyramid: when to use it, install, size choice, checks.
- `references/flags.md` - CLI flags of the tested versions and output files.
- `references/worked-example-empiar10499.md` - a public worked example (bacterial ribosomes, the Zenodo benchmark).
