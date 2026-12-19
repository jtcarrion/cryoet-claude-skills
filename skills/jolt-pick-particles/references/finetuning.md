# Fine-tuning Topaz on your own tilt images (`jolt finetune`)

Fine-tuning shows Topaz your particles on your raw tilts and continues training from an existing model. It can help a lot,
and it can also make picking **worse**. So: try the released weights first, fine-tune only with good labels, and keep the new
model only if it wins on tilt series it never saw.

## 1. Is it worth it?

| situation | advice |
|---|---|
| ribosome-like particle, nothing tried yet | run the Topaz-Tilt generalist weights as they are, on 2-3 series. Often enough |
| the generalist misses many particles AND several series are well labeled | fine-tune |
| one series with a few scattered labels | do not: this made picking worse than the untouched generalist. Label more, or use DoG |
| another particle, known size, no labels | DoG picker first (`dog-picker.md`) |
| another particle with good labels | run DoG at its size first, as the result to beat; then fine-tune (section "Particles other than ribosomes") |
| very small particles in crowded cells (nucleosomes) | promise nothing; no picker tested was reliable. Say so before spending GPU time |

The released weights were trained on **ribosomes only** (EMPIAR-10499, EMPIAR-11983, CZI DS-10301). Scores on those datasets
look better than they would on new data, unless the scored series were held out of that training.

## 2. Labels

- **How many** (rule of thumb, not a measured threshold): 3-5 labeled series or more and a few hundred particles, plus the
  held-out series. How completely each image is labeled matters more than the number of series: label most of the visible
  particles in a few series rather than a few particles in many. Some gaps are fine, because training treats unlabeled
  pixels as unknown.
- **3D labels are best** (`LABELS_3D`): each particle is projected into every tilt, including tilts too noisy to label by eye.
  They must be in tomogram pixels **at the tilt-stack pixel size**, for the **same alignment** as the JOLT project, in the
  frame of `LABELS_FRAME`: `warp` (default) **only** for coordinates in Warp's tomograms, otherwise `teamtomo` (TeamTomo, IMOD
  `clip rotx`, CZI portal). Ask which program made the tomograms; do not assume.
- **2D labels** (`LABELS_2D`): raw, unaligned tilt pixels, image named by stack index (`tilt_07`).
- STAR file: one for all series (`rlnTomoName` or `rlnMicrographName`), or a path pattern with `{ts}`. Series without labels
  are skipped.
- **Good sources**: refined or 3D-classified particles, published coordinates, careful manual picks. JOLT's own picks are a
  weak source (untested): they mostly teach the model what it already finds. Filter and inspect them first, and never use
  them as the held-out truth.
- **Held-out series** (`HELDOUT_TS`): at least 2, or 10-20% of the labeled series, spanning thin and thick, low and high
  defocus. Split by series, never by tilt. Every held-out series needs labels, or `jolt finetune` stops. Two series are too few
  for a rare particle: hold out enough for several tens of labeled particles, or train several times with different series held
  out and report each run. Leave bad series out with `EXCLUDE_TS`.

## 3. Check the labels before training (do not skip)

Misplaced labels give no error, only a useless model. Build the training data without training (CPU, minutes):
```bash
"$S/scripts/submit_jolt.sh" finetune JPROJ=<imported project> LABELS_3D=<labels.star> LABELS_FRAME=warp \
    HELDOUT_TS=<a,b> MODEL=generalist BUILD_ONLY=1
"$CRYOET_PYTHON" "$S/scripts/show_2d_picks.py" --stack <TS>.st --tlt <TS>.tlt \
    --picks <JPROJ>/finetune/labels/<TS>_labels.star --diameter-A <D> --apix <A> --high 30 --check-labels --out <TS>_labels.png
```
Run it on every labeled series, or at least on every training source. **The verdict decides, and a bad one stops the workflow:**
- `OK` (exit 0): go on.
- `STOP, do not train` (exit 3): do not submit training. Show the user the picture and the reason, and fix the labels first.
- `CANNOT TELL` (exit 4): too few labels to measure. Look at the picture with the user and let them decide.

It compares the labels with shifted copies at 0 degrees **and** at a high tilt, because a wrong frame looks perfect at 0 degrees and
trains without any error. By eye, correct and shifted circles can look alike in crowded cells. The cutoffs are working values from
one in-cell ribosome dataset; for very small particles a `STOP` for "no clear signal" may only mean they are too faint to measure.

| what you find | likely cause |
|---|---|
| good at 0 degrees, much weaker or off-center at high tilt | wrong z, or wrong frame: try the other `LABELS_FRAME` |
| off-center by the same distance everywhere | wrong pixel size or origin |
| right on some series only | those series were re-aligned after labeling: import that alignment, or exclude them |

`<JPROJ>/finetune/finetune.log` also gives the labels per image. Show the user the overlay and these counts.

## 4. Train

```bash
"$S/scripts/submit_jolt.sh" finetune --time 06:00:00 JPROJ=<imported project> LABELS_3D=<labels.star> \
    HELDOUT_TS=<a,b> MODEL=generalist
```
One GPU; about 1 hour on an A100 with default settings. Ask before submitting. Training does not scale over several GPUs.

| setting | advice |
|---|---|
| `MODEL` | **required choice.** `generalist` (= `JOLT_WEIGHTS`) for ribosome-like particles near 10 A/px; `resnet16` (stock Topaz) is the usual start for anything else, though the two starts have not been compared there; or a `.sav` path |
| pixel size | tilt stacks near 10 A/px for ribosome-sized particles. The network sees 91 pixels, about 910 A there |
| `EPOCHS`, `EPOCH_SIZE` | keep 12 x 1000 steps; too little training was the main weakness of older defaults. Shorter can be enough from the generalist with densely labeled images |
| `LABEL_RADIUS` | size of the **label** disc, not the particle: 3 px at 10 A/px, i.e. keep about 30 A at other pixel sizes |
| `NUM_PARTICLES_FACTOR` | leave at 1.5: true particles / labeled particles. Change it only if you know better. It does not repair sparse labels |
| learning rate, units, minibatch, tilt range, `--select average` | leave at the defaults. Averaging the last epochs is steadier than taking the single best one |

**A seed does not make training repeatable.** Topaz 0.3.18 draws its training crops from an unseeded random generator, so two runs
with the same `SEED` give slightly different weights. Keep the `.sav` file you used; do not count on recreating it. Small
differences between two models can be this alone: train twice before claiming one setting beats another.

Do not call `topaz train` directly: stock Topaz 0.3.18 miscalculates the class prior for 2D images, and its sampler slows down
with many labels. The `finetune` step handles both, and JOLT normalizes the tilts.

### The particle-count setting, and a Topaz bug behind it

Labels are never complete, so Topaz must be told roughly how many particles are really there. Otherwise it treats every
unlabeled particle as background.

**The user's decision: `NUM_PARTICLES_FACTOR`** = true particles / labeled particles.
| labels | value |
|---|---|
| most visible particles labeled, or unsure | 1.5 (default) |
| a careful count on a few tilts shows about 1 in 3 labeled | 3 |
| believed complete | still a little above 1, e.g. 1.1; 1 or less is refused |

It is not a tuning knob: change it because of a count, not to improve a score. It cannot rescue sparse labels.

**Not the user's decision: the Topaz 0.3.18 miscount.** Say this plainly if it comes up, and do not ask the user to choose.
- Stock Topaz 0.3.18 counts each 2D label disc as a 3D block: (2r + 1) times too many pixels, 7 times at radius 3.
- JOLT sends Topaz the correct value, but Topaz compares it with its own inflated count. At the default settings it then always
  looks too small, **whatever the labels**. JOLT stops with "Topaz switched GE-binomial to PN ... raise --num_particles".
- **Do not follow that advice by guessing.** Topaz trains on the *difference* between the two values. On such an install a factor
  of 10 acts like 4, without any warning.
- The `finetune` step measures the miscount in the installed Topaz. If it finds one, it adds exactly the excess to the factor
  (1.5 becomes 7.5 at radius 3), so the difference is what was intended. It prints a "note:" line. A corrected Topaz gets the
  plain value. The version number does not tell the two apart: both say 0.3.18.
- Consequence: the `num_particles` and `pi` in the log and in `jolt.yaml` include the correction. Do not copy them to another
  run or report them as particle counts. Ignore Topaz's "estimated max precision" and adjusted precision in that case.
- Running an **older** `jolt finetune` by hand: check first with
  `"$(dirname "$JOLT_TOPAZ_BIN")/python" -c "from topaz.stats import pixels_given_radius as p; print(p(3, 2))"`.
  29 is correct: use the plain factor. 203 is the bug: use `--num_particles_factor` 7.5 (your factor + 6 at radius 3).
- Correcting twice would be as wrong as not correcting. The step therefore first asks whether the installed JOLT corrects the count
  itself (a function named `fix_label_disc_count`, in JOLT from `13c32f7` on) and then passes the plain values. The version this skill
  installs has it, so the correction above only concerns older installs.
- After training, the step prints "class prior check": what Topaz trained on, next to what was intended. If they differ, the step
  fails: do not use those weights. Whoever runs JOLT by hand can check it: pi - p_observed = (factor - 1) x label fraction.

## 5. Does it beat the starting model? (mandatory)

Run both models on the **held-out series only**, with identical settings, in two separate JOLT projects so that nothing is
overwritten:
```bash
FT=<JPROJ>/finetune/train/...        # the "fine-tuned weights:" line at the end of the training log
for m in start ft; do
  [ $m = start ] && W="$JOLT_WEIGHTS" || W="$FT"     # started from resnet16? use W=resnet16 for start
  "$S/scripts/submit_jolt.sh" all --gpus 1 JPROJ=<dir>/compare_$m WARP_DIR=<warp dir> TOMO_REF=<tomogram> \
      WARP_SETTINGS=<settings> TS=<held-out series> RADIUS=8 TOP_K=1200 SEED=0 WEIGHTS="$W"
done
```
Then score both with `check_picks.py --star <dir>/compare_<m>/joint_optimize/*/*_particles.star --ref <3D labels> --top <N> ...` and show
the user, side by side: labels found / labels, number of particles, and the shifted control. If the generalist was not the
starting model but suits the target, add it as a third run.
- Use **only series that were held out of training**. With a single held-out series the result is indicative, not a decision; say so.
- Compare at an **equal number of particles** per tomogram (`check_picks.py --top N`,
  the best-scored N of each run; try two or three values of N), and write down which weights file
  each run used.
- **Keep the starting model unless the new one clearly finds more.** With two series and few
  labels a small difference is noise; say so.
- A tie is a common result when the starting weights already know the particle. It is a useful answer: keep the starting weights.
- Held-out AUPRC in the log is only a sanity check. Its values are low even when training worked (incomplete labels, scored
  per pixel), and they cannot be compared between datasets.

## Particles other than ribosomes

Evidence here is thin, so treat this as a plan to test, and tell the user so.
1. **Set a baseline without training**: DoG at the particle's size, through JOLT, with the shifted control. For a particle with a
   distinctive shape, such as a hollow ring, a simple filter for that shape can match or beat a fine-tuned network.
2. **Find where particles are lost** before training. If the 2D picks already sit on most known particles in several tilts but the
   3D set misses them, the loss is in JOLT's 3D step, and better 2D weights will not fix it. Test `--search_radius` there
   (via `EXTRA=` on `optimize`) on a few series; there is no setting that suits every particle.
3. **Rare particles**: labels from a few similar-sized rare species can be trained together. Leave out a species that greatly
   outnumbers them or looks like a ribosome; the model drifts toward it.
4. **Where the labels came from limits the answer.** Labels made by another program only show agreement with that program.
5. **Plan a sorting step.** Most 3D positions will match no known particle. That does not make them false, but they need 3D
   classification before use.

## 6. Use the weights

- Pass them explicitly: `WEIGHTS=<path>` in any project, or `WEIGHTS=finetuned` in the project they were trained in. Once a
  project has fine-tuned weights, `detect` refuses to guess. (`jolt detect_2d` called by hand uses them automatically.)
- Two different settings are both called `--radius` in JOLT. `LABEL_RADIUS` (`jolt finetune --radius`, 3 px) is the size of the label
  disc; `RADIUS` (`jolt detect_2d --radius`, 8 px) is the minimum distance between picks, about the particle radius.
- Check the selection cuts again: thresholds tuned on another picker do not carry over.
- Weights carry over to the same kind of particle at the same pixel size, on raw tilts. Check them on 2-3 series there too.
- A `.sav` file is a Python pickle and can run code when loaded: use only files from a source you trust.

## Symptoms

| symptom | cause and check |
|---|---|
| stops: "p_observed = 0" | image names and labels do not match |
| stops: switched from GE-binomial to PN | a JOLT older than `13c32f7` was run by hand with stock Topaz 0.3.18, which counts label pixels (2r + 1) times too high and then rejects JOLT's correct value. The skill's `finetune` step measures this and cancels it; use that step. By hand: `--num_particles_factor 7.5` at radius 3 |
| the log shows a large `num_particles` and `pi` | expected with that Topaz: they include the correction (see the "note:" line) |
| loss saturates within a few steps | tilts not normalized: someone bypassed `jolt finetune` |
| held-out AUPRC flat from the start | suspect label positions first (section 3) |
| much slower than about an hour | the log does not mention the fast sampler (needs Topaz 0.3.18), or training ran on the CPU |
| few or poor picks afterward | wrong pixel size, sparse labels, or other weights than you think: read the `2D weights:` line in the detect log |
