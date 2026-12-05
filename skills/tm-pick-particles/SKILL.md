---
name: tm-pick-particles
description: Pick particles of a KNOWN structure in cryo-ET tomograms by template matching with WarpTools ts_template_match on a WarpTools project, with the controls that make a template-matching result mean something - a contrast check (Warp TM needs bright protein; tomograms reconstructed with --dont_invert are dark and give wrong peaks with no error), a private processing folder with bright reconstructions, a template set made from an EMDB map or your own map (the template, its mirror for the hand test, a shape-only low-pass null and a featureless cylinder null), a positive control on a species with known positions to prove the set-up and calibrate the threshold, scoring against the nulls and the positive control with raw counts, a cross-template score check at the same positions, threshold selection with threshold_picks, and the hand-off of a particle STAR (normalised coordinates) to relion-refine. Use this whenever the user wants template matching, to find a known complex (from an EMDB entry or a PDB model) in tomograms, mentions ts_template_match, pytom-match-pick-like searches, cross-correlation picking or a CC/score threshold, asks whether a TM hit is real, why TM finds gold or membranes, or which TM threshold to use - even if they only say "find GroEL in my tomograms" or "search for this EMDB map".
---

# Template matching: known structure -> controlled WarpTools TM -> checked particle STAR

WarpTools `ts_template_match` correlates a template with every tomogram over all orientations (local-SD normalised,
then divided by the 68th percentile of |score|) and writes per-tomogram peak lists. A score on its own proves nothing:
gold, membranes and any blob of the right size score well. This skill runs TM **with controls** - a positive control
that proves the set-up works on this data, a mirrored template for the hand, and two null templates (the target
blurred to its shape, a featureless cylinder) - and reports what beats the controls, with raw counts. The user
chooses the target, thresholds and what to export; the scripts only measure. Never write into the source processing
folder: TM runs in a private copy.

## Setup check (do this first)

> **No shell or restricted permissions?** Read `~/.config/cryoet-skills/config.sh` (or `$CRYOET_SKILLS_CONFIG`)
> directly and apply the same checks to its keys (`WARP_ENV_SCRIPT` empty = not installed: stop as described below).
> Say the live check was not run, then keep going: give the exact commands with named placeholders for values you
> could not read. Never stop at a prose promise ("I'll check ...").

```bash
S="${CLAUDE_SKILL_DIR}"
source "$S/scripts/_lib/cryoet_config.sh" || echo "no config: run the cryoet-workflow skill's setup first, then stop"
cryoet_require CRYOET_PYTHON                                           # numpy, scipy, mrcfile for the helpers
cryoet_have warp || echo "WarpTools NOT CONFIGURED"
( cryoet_activate warp && WarpTools ts_template_match --help 2>&1 | head -60 )   # the flags of THIS build
[ -n "${SITE_NOTES_FILE:-}" ] && cat "$SITE_NOTES_FILE"                # site rules - obey them
```
- **No config**: hand off to `cryoet-workflow` setup; never guess partitions or env paths.
- **WarpTools not configured**: say so and stop the matching; point to warptools-preprocess (install/configure).
  Questions about thresholds, controls or existing TM outputs can still be answered from the files.
- **Read this build's `--help` before writing a command.** Builds differ from the web docs (some have
  `--max_missing_tilts`, `--override_suffix`, `--dont_save_corr`, `--optimize_poses`, `--tophat`; older ones lack
  them). Drop or replace any flag the help does not list (`references/flags.md`).
- Needs a WarpTools project whose tilt series have alignment and CTF (`ts_ctf` done) - from warptools-preprocess.

## Inputs / Outputs (handoff)

| artifact | path pattern | produced / consumed | by |
|---|---|---|---|
| Warp project (settings, tilt-series XMLs, `.tomostar`) | `<warp>/*.settings`, `<warp>/<processing>/*.xml` | consumed | warptools-preprocess (`stages.warptools-preprocess`) |
| tomograms of the arm (contrast check, gold) | `<processing>/reconstruction/<ts>_<A>Apx.mrc` | consumed | warptools-preprocess (`tomograms`) |
| target map (EMDB or own) + pixel size | `<map>.mrc/.map` | consumed | user / EMDB / relion-refine / m-refine |
| reference coordinates for the positive control | particle STAR (published set, own refined particles) | consumed | user / relion-refine / any picker |
| private TM folder (XML copies, bright reconstructions) | `<TMPROC>/*.xml`, `<TMPROC>/reconstruction/` | produced | this skill (`prepare_tm_folder.sh`, `recon_for_tm.sbatch`) |
| template set | `<templates>/<name>{,_mirror,_shape,_cyl}.mrc`, `<name>_templates.json` | produced | this skill (`make_templates.py`) |
| TM peaks + score volumes | `<TMPROC>/matching/<ts>_<A>Apx_<run>.star`, `..._<run>_{corr,angleid}.mrc` | produced | this skill (`tm_run.sbatch`) |
| scores vs controls | `score_tm.py --json`, `cross_scores.py` output | produced | this skill |
| selected particles (normalised 0-1 coordinates) | `<TMPROC>/matching/<ts>_<A>Apx_<out_suffix>.star`, combined STAR | produced -> consumed | this skill -> relion-refine (export with `NORMALIZED_COORDS=1`) |

Project record (`<PROJECT>/cryoet_project.json`, if any): read inputs with
`"$CRYOET_PYTHON" "$S/scripts/_lib/project_state.py" get <PROJECT> stages.warptools-preprocess`. Record:
```bash
P="$S/scripts/_lib/project_state.py"
"$CRYOET_PYTHON" "$P" set <PROJECT> stages.tm-pick-particles '{"status":"..","tm_processing":"<TMPROC>","templates":"<dir>","log_dir":"<dir>"}'
"$CRYOET_PYTHON" "$P" add <PROJECT> particle_sets '{"name":"tm_<target>_<tag>","star":"<abs star>","coords":"normalized","frame":"warp","n_particles":<n>,"source":"tm-pick-particles","parent":"<arm>","template":"<map + hand>","threshold":<x>}'
"$CRYOET_PYTHON" "$P" add <PROJECT> decisions '{"what":"TM <target>","choice":"..","evidence":"positive control, nulls, counts"}'
```
Tell the user: build, pixel sizes, templates and hand, controls and their numbers (raw counts), job ids and logs, and
what each threshold keeps.

## Always ask (never default silently)

1. **Target and map**: EMDB id or file, its pixel size, the expected copy number (abundant vs rare), and the symmetry
   (`--symmetry`, e.g. `C7`; C1 if unsure - symmetry only speeds up the search).
2. **Positive control**: a species with known positions in the same tomograms (published coordinates, your own
   refined particles) and its map. Without one there is no calibration: say the result will be uncalibrated.
3. **Series**: 1-3 well-aligned series first (the decision gate below), the rest only if the test passes.
4. **Compute**: GPUs and walltime - estimate first with `python3 "$S/scripts/tm_cost.py" --dims X,Y,Z --subdiv <n>
   --sym <S> --runs <r> --tomos <t>` (each finer angular step is 8x the cost; 15 deg (`--subdivisions 2`) is often the
   only option that fits a budget for small targets or fine pixel sizes) - and that the jobs may be submitted.
5. **Compartment** (if the target lives in one, e.g. nucleosomes in the nucleus): a mask per tomogram, its grid and
   frame. Peaks outside it are certain false positives - the best control when the reference is incomplete.
6. **Threshold and export**: after scoring - show the counts first.

## Procedure

1. **Contrast gate.** `"$CRYOET_PYTHON" "$S/scripts/check_contrast.py" --tomo <processing>/reconstruction/<ts>_<A>Apx.mrc [--ref <known.star> --ref-angpix <A>]`
   - BRIGHT: TM can read these tomograms (link them in step 2).
   - DARK (typical when reconstructed with `--dont_invert` for RELION/M): bright reconstructions are needed.
   - UNCLEAR: no gold tail and no known particles given - pass `--ref <known positions>` (gold-free lamellae need it).
   - No reconstructions at all: reconstruct bright ones (step 2); `tm_run.sbatch` re-runs this gate before matching
     (`CONTRAST_GATE=1`, default; `REF_STAR`/`REF_ANGPIX` for the known-particle test): it stops on DARK and warns on
     UNCLEAR (the positive control then decides).
   Never point TM at dark tomograms - it finds holes and gaps with plausible scores.
2. **Private TM folder**, one per tomogram pixel size: `bash "$S/scripts/prepare_tm_folder.sh" <source processing dir>
   <TMPROC> [--series "a b"]` copies the XMLs (`--link-tomos <A>` links existing BRIGHT reconstructions). Otherwise
   reconstruct there (`ANGPIX="10 5"` does several pixel sizes in one job):
   `CRYOET_SBATCH_OPTS="-o <log>/recon_%j.out" SETTINGS=<.settings> TMPROC=<TMPROC> ANGPIX=<A> [SERIES="a b" TOMOSTAR_DIR=..] cryoet_submit gpu 1 01:00:00 "$S/scripts/recon_for_tm.sbatch"`
   and re-run step 1 on the result (must say BRIGHT).
3. **Templates.** For the target and for the positive control:
   `"$CRYOET_PYTHON" "$S/scripts/make_templates.py" --map <map> --name <target> --outdir <templates> [--shape-lp 40]`
   -> `<target>.mrc`, `_mirror.mrc` (the other hand), `_shape.mrc` (null 1), `_cyl.mrc` (null 2), and the suggested
   `--template_angpix` / `--template_diameter`. EMDB maps are not guaranteed to have the hand of your tomograms: run
   both hands until the positive control has shown which convention applies to this data. If it WARNs that Warp's
   20 %-of-max mask covers little of the envelope (peaky maps: DNA-rich, high resolution), re-run with `--lowpass
   <2-3 x tomogram A/px>`; otherwise Warp matches a few hot spots.
4. **Runs file + TM.** One line per run, `name|template|template_angpix|diameter_A|symmetry[|extra flags[|series]]`
   (the optional series list limits that run, e.g. an extra template on one tomogram only):
   ```
   ctrl|<templates>/ctrl.mrc|<A>|<D>|C1
   ctrl_mirror|<templates>/ctrl_mirror.mrc|<A>|<D>|C1
   target|<templates>/target.mrc|<A>|<D>|C7
   target_mirror|<templates>/target_mirror.mrc|<A>|<D>|C7
   target_shape|<templates>/target_shape.mrc|<A>|<D>|C7
   target_cyl|<templates>/target_cyl.mrc|<A>|<D>|C7
   ```
   Show the exact commands with `DRY_RUN=1 ... bash "$S/scripts/tm_run.sbatch"` (prints every WarpTools call), check
   the flags against `--help`, then submit only after the user agrees:
   `CRYOET_SBATCH_OPTS="-o <log>/tm_%j.out" SETTINGS=<.settings> TMPROC=<TMPROC> TOMO_ANGPIX=<A> RUNS=<runs.txt> SERIES="<ts>" TOMOSTAR_DIR=<dir> cryoet_submit gpu <G> <HH:MM:SS> "$S/scripts/tm_run.sbatch"`
   Defaults: `--subdivisions 3` (7.5 deg), `--npeaks 2000`, `--peak_distance` 0.75 x diameter - for crowded targets
   set `PEAK_DIST` below the 5th percentile of the known nearest-neighbour distance (`score_tm.py` prints it) and
   raise `NPEAKS` to several times the expected copies. Memory: the job default 64G fits ~10 A/px; give ~12-16x the
   float32 tomogram size at finer pixel sizes (`CRYOET_SBATCH_OPTS="--mem=128G"` for an 8 GB tomogram). Each run gets
   its own template file name, so score volumes cannot overwrite each other (General rules). Measured times go to
   `<TMPROC>/logs/tm_timings.tsv`; `tm_cost.py --calibrate <TMPROC>` re-estimates the rest from them.
   `TIME_BUDGET_MIN` (a few minutes under the walltime) skips lower-priority runs that would not fit - list runs in
   priority order. The job log records the skill version it ran. Status:
   `python3 "$S/scripts/tm_status.py" <TMPROC>`. Record job ids and return; do not poll.
5. **Positive control (gate).** `"$CRYOET_PYTHON" "$S/scripts/score_tm.py" --tmproc <TMPROC> --angpix <A> --runs ctrl ctrl_mirror --positive ctrl ctrl_mirror --ref <known.star> --ref-angpix <ref A/px> [--incomplete-ref] [--mask '<dir>/{ts}.mrc' [--mask-flip-z]]`
   -> recall of the known particles vs the number of peaks taken (0.5-8 x N), next to a shifted-reference and a
   random chance level, and precision of the top N, all with raw counts. It must be far above chance, and one hand
   clearly above the other: that hand is the convention for every EMDB template on this data (for pseudo-symmetric
   targets such as nucleosomes the hand difference can be small at 10 A/px - then say "hand not resolved").
   - **Reference incomplete** (a published subset): `--incomplete-ref`; read recall, precision is only a lower bound.
   - **Target = control** (the only known positions are the target's own): the recall is the control, but it is
     optimistic if the template was averaged from those particles or the positions came from template matching; add
     the compartment mask as the independent false-positive count.
   If the control fails, fix the set-up (contrast, pixel size, hand) before reading the target at all.
6. **Target vs nulls (gate).** `score_tm.py ... --runs target target_mirror target_shape target_cyl --exclude <known.star> --exclude-angpix <A>`
   (exclude the control species and anything else already known; add `--mask` to count certain false positives
   outside the compartment, `--restrict-mask` to score inside only) and
   `"$CRYOET_PYTHON" "$S/scripts/cross_scores.py" --tmproc <TMPROC> --angpix <A> --target <target in the right hand> --others <target>_shape <target>_cyl ctrl --exclude <known.star> --exclude-angpix <A> [--mask ...]`
   Specific signal: more high peaks than the nulls, and at the target's own peaks the target scores clearly above its
   shape null (paired difference > 0 in most). Equal to the shape null = generic blobs of the right size, not the target.
   The MIRRORED template is often the sharpest null: same shape, mass and size, only the hand differs - a template
   that clearly beats its mirror (recall, paired scores) is seeing chiral detail.
   With refined orientations of known particles (a RELION refinement of them, template = that map):
   `"$CRYOET_PYTHON" "$S/scripts/angle_check.py" --tmproc <TMPROC> --angpix <A> --runs <target> <target>_shape --data <run_data.star> --data-angpix <A>`
   - agreement within 30 deg far above shuffled pairing = TM recovers orientations, not only positions.
   Detection is not picking: report separately whether the controls are beaten AND whether any threshold gives a
   usable set (score tail, certain false positives outside the compartment, recall at that threshold).
7. **Scale up** to all series only if steps 5 and 6 pass (same runs file; drop the nulls only if the user agrees).
8. **Threshold and export.** Calibrate the threshold on the positive control (score where its precision drops),
   apply it with `WarpTools threshold_picks --settings <.settings> --input_processing <TMPROC> --in_suffix <run> --out_suffix <run>_thr<x> --minimum <x> [--out_combined <file.star>]`,
   show counts per series and in total, let the user choose, then hand off to relion-refine
   (`export_particles.sbatch` with `INPROC=<TMPROC>`-matching geometry, `NORMALIZED_COORDS=1`). The refined map is the
   final test: compare with a random-position control set of the same size.

## Decision gates (summary)

| gate | show the user | rule |
|---|---|---|
| cost | `tm_cost.py` estimate for the plan (angular step, pixel size, runs, tomograms) | fits the approved budget, with 1.5x walltime; not TOO LARGE (cuFFT limit) |
| contrast | `check_contrast.py` verdict per tomogram | TM only on BRIGHT tomograms |
| set-up | positive control recall vs shifted/random chance, both hands (raw counts) | must be far above chance; pick the hand or say "not resolved" |
| specificity | target vs shape and cylinder nulls: counts above thresholds, paired cross-scores; peaks outside the compartment mask | no more than the nulls = no evidence; report as negative |
| scale-up | the two gates above on 1-3 series | expand only on a pass, with the user's OK |
| threshold | counts kept per threshold, control precision at that score | user chooses; never auto-select |

## General rules (symptom -> check)

- **Contrast.** Warp TM needs bright protein. Symptom on dark tomograms: peaks in empty gaps, no enrichment at known
  particles. Check: `check_contrast.py` (gold beads give the strongest tail: bright tail = protein bright).
- **Output naming trap.** WarpTools names `_corr` / `_angleid` volumes after the template FILE; `--override_suffix`
  renames only the peak STAR. Two runs that share a template file (e.g. the same template with and without a flag)
  overwrite each other's volumes, without error. `tm_run.sbatch` gives every run its own file name.
- **Hand.** An EMDB map may be mirrored relative to your tomograms; the wrong hand still finds particles, just far
  fewer. Check: the positive control, both hands; apply the winning convention to every EMDB template.
- **Scores are relative.** After Warp's normalisation a "good" score differs between datasets, pixel sizes and
  templates; a fixed cut such as 3 can drop most true particles of a large complex. Calibrate on the positive control.
- **Gold and membranes score high** with any compact or edge-like template. `score_tm.py` removes peaks near very
  bright blobs (gold) and reports them; the cylinder null shows how much a featureless shape scores.
- **Shape is not identity.** A target that scores no better than its own low-pass shape at its peaks has found
  objects of the right size, not the target. Report it as negative, with the caveats (pixel size, abundance).
- **Sensitivity is limited by pixel size and size.** At 10 A/px, complexes much smaller than a ribosome carry little
  detail beyond their envelope; a negative result there is weak. Say so; finer pixel size or an injection-recovery
  test (planting the template into a tomogram and re-finding it) measures what TM can see.
- **Size limit.** Warp's padded matching volume must stay below 2^31 voxels (cuFFT): larger tomograms crash-loop with
  `CUFFT_INTERNAL_ERROR` and never finish. `tm_cost.py --tomo <file>` checks it (exit 3); `tm_run.sbatch` refuses such
  tomograms and kills a run after `MAX_CRASHES` (3) worker crashes. Use a coarser pixel size or a Z-cropped tomogram.
  A second limit: Warp FFTs `--batch_angles` (default 8) orientations at once over the whole padded tomogram; padded
  voxels x batch above ~4 G dies with `CUFFT_EXEC_FAILED` (7.84 A/px, 1024x1024x512). `tm_cost.py` exits 5 with a safe
  value and `tm_run.sbatch` adds `--batch_angles` itself; it costs no speed per orientation.
- **Validate every re-made template on known positions before spending on it.** A re-aligned, re-centred or
  symmetrised copy of a working map can fail even when it correlates 0.98 with the original after rotation: a
  C2-aligned nucleosome map found 4-7/412 known positions (with C1 or C2) where the original found 59 (lessons 19).
  Run the copy and the original side by side at 15 deg on one tomogram (minutes) and require similar recall; likewise
  run C1 next to any `--symmetry Cn` search before trusting the symmetric one.
- **Coordinates.** TM STARs hold coordinates normalised to 0-1 of the tomogram; export with normalised coordinates
  or multiply by the tomogram size in voxels first. Same alignment for picks and export (the TM folder's XMLs).
- **Whitening.** Measure, do not assume: compare a run with and without `--whiten` on the control (it may change
  nothing). Use a separate template file name for the second run.
- **Series names contain underscores.** Peaks, tomograms and references are matched by the full series name
  (`.tomostar` / `_<A>Apx` stripped). Symptom of a mismatch: `score_tm.py` WARNs "no reference particles".
- **Incomplete references.** A published subset makes precision meaningless (unmatched peaks may be real): read recall
  vs peaks taken against the shifted-reference chance, and count peaks outside a compartment mask as the false-positive
  rate. Recall is optimistic when the template was averaged from those particles.
- **Crowded targets.** `--peak_distance` above the true neighbour distance merges particles; set it from the reference's
  nearest-neighbour distances and raise `--npeaks`.
- **Report raw counts** with every precision/recall (matched / labelled, peaks, chance level).

<!-- TODO(jolt-preprint) -->
- **Abundant targets with a trained 2D detector.** If `cryoet_have jolt` succeeds and the target is abundant and
  covered by the detector's training (e.g. ribosomes), offer jolt-pick-particles first: it picks without a template
  and also refines the tilt-series alignment. TM is the route for a known structure without a detector, or to test
  for a specific complex.

## References
- `references/flags.md` - ts_template_match / threshold_picks flags, outputs and naming, build differences.
- `scripts/tm_cost.py` - GPU-time estimate (voxels, angular step, symmetry), calibrated from your own runs.
- `references/controls.md` - why each control, how to read the numbers, injection-recovery.
- `references/lessons.md` - the hard-won rules in detail.
- `references/worked-example-empiar10499.md` - a public worked example (70S control, GroEL search in one tomogram).
- `references/worked-example-nucleosomes.md` - a hard case: nucleosomes in nuclear lamellae, incomplete labels, mask.
