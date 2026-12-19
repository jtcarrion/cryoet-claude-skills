---
name: membrane-segment
description: Segment membranes in the tomograms of a cryo-ET project with membrain-lite (a small, fast network taught by MemBrain-seg) and measure how far each picked particle lies from the nearest membrane - as a pipeline stage after tomogram reconstruction, with a pinned public installer, one GPU (or CPU) job for the whole dataset that can be resumed, a required look at the pictures, a contrast rule, a comparison with chance, an optional check against full MemBrain-seg, and pick sets labeled or split by membrane distance for relion-refine. Use this whenever the user wants membranes segmented in a Warp/cryo-ET project, wants membrane masks for many tomograms, asks which particles are on, near or away from a membrane, wants to remove false picks on membranes or keep only membrane-bound particles, or mentions membrain-lite, MemBrain or a membrane mask in a subtomogram-averaging project - even if they only say "segment the membranes" or "my picks sit on the membrane". Also says when full MemBrain-seg is the right tool instead (membrane surface, thickness, curvature, two leaflets).
---

# Membrane masks and pick-to-membrane distances

[membrain-lite](https://github.com/jtcarrion/membrain-lite) marks membranes in a tomogram at 20 Å per voxel, in seconds.
This skill installs a tested version, runs it on a whole dataset, makes sure somebody looks at the result, and adds a
membrane distance to every pick. **It never removes picks by itself**: some real particles sit on membranes.

## Which tool
| the user wants | use |
|---|---|
| distances from picks to membranes, splitting a pick set, a quick overview of many tomograms | **this skill** |
| the membrane itself as a result: surface, thickness, curvature, two leaflets, a figure of the segmentation | full [MemBrain-seg](https://github.com/teamtomo/membrain-seg) - 20 Å masks cannot show these |
| picks removed on a dataset nobody has tested | this skill, plus the MemBrain-seg comparison in `references/guide.md` first |

## Setup check (do this first)

> **No shell or restricted permissions?** Read `~/.config/cryoet-skills/config.sh` (or `$CRYOET_SKILLS_CONFIG`)
> directly: `MEMBRAIN_LITE_BIN` empty = not installed. Say the live check was not run, then keep going: give the exact
> commands with named placeholders for values you could not read. Never stop at a prose promise.

```bash
S="${CLAUDE_SKILL_DIR}"
source "$S/scripts/_lib/cryoet_config.sh" || echo "no config: run the cryoet-workflow skill's setup first, then stop"
cryoet_require CRYOET_PYTHON                       # numpy, scipy, mrcfile for the checks
[ -x "${MEMBRAIN_LITE_BIN:-}" ] && cat "$(dirname "$MEMBRAIN_LITE_BIN")/../VERSION" || echo "membrain-lite NOT INSTALLED"
source "$S/scripts/versions.sh"; echo "tested $MEMBRAIN_LITE_TESTED_COMMIT | newest $(git ls-remote "$MEMBRAIN_LITE_REPO_URL" HEAD | cut -f1)"
[ -n "${SITE_NOTES_FILE:-}" ] && cat "$SITE_NOTES_FILE"      # site rules - obey them
```
- **Not installed**: offer the installer, show `bash "$S/scripts/install_membrain_lite.sh" --prefix <DIR> --dry-run`, and
  after a yes submit it: `cryoet_submit cpu 0 01:00:00 "$S/scripts/install_membrain_lite.sh" --prefix <DIR>`. It needs
  internet and several GB (PyTorch; if PyPI is slow, add `--torch-index https://download.pytorch.org/whl/cu126`), and prints the `MEMBRAIN_LITE_BIN` line for the config. Do not segment until then,
  and do not guess a path.
- **Newer public version than the tested one**: say so and let the user decide; a new version goes into a new folder.

## Inputs / Outputs (handoff)

| artifact | path pattern | produced / consumed | by |
|---|---|---|---|
| deconvolved tomograms, about 10 Å per voxel | `<processing>/reconstruction/deconv/*.mrc` | consumed | warptools-preprocess, teamtomo-preprocess (`stages.warptools-preprocess.tomograms`) |
| picks of the SAME alignment arm | particle STAR, pixels from the tomogram corner | consumed | jolt-pick-particles (pixels: nothing to set), tm-pick-particles (0-1 coordinates: `NORMALIZED=1`), any picker |
| masks (0/1, 20 Å, full volume) and pictures | `<OUT>/<tomogram>_membrane.{mrc,png}`, `summary.csv` | produced | this skill |
| which pictures to open; distances against chance | `<OUT>/check.txt`, `<OUT>/distance_report.{txt,json,png}` | produced | this skill |
| labeled or split pick sets | `<OUT>/<name>.star` with `_rlnMembraneDistanceAngst` | produced -> consumed | relion-refine |

Record in `<PROJECT>/cryoet_project.json`, if there is one:
```bash
P="$S/scripts/_lib/project_state.py"
"$CRYOET_PYTHON" "$P" set <PROJECT> stages.membrane-segment '{"status":"..","masks":"<OUT>","arm":"<arm>","contrast":"dark|bright","threshold":0.7,"version":"<commit>","looked_at":["<png>",".."],"jobs":[..]}'
"$CRYOET_PYTHON" "$P" add <PROJECT> particle_sets '{"name":"<set>_mem<cutoff>","star":"<abs star>","coords_angpix":<A>,"n_particles":<n>,"source":"membrane-segment","parent":"<set>"}'
```

## Always ask (never default silently)
1. **What for**: an overview, labeled picks, or a split by distance? Are membrane-bound particles wanted or unwanted?
2. **Which tomograms** (alignment arm) and which pick set. Both must come from the same arm.
3. **Compute**: one GPU is enough for hundreds of tomograms; a CPU works for tens.
4. **The cutoff**, only after the report. Show counts; the user chooses.

## Procedure

1. **Contrast: look, do not guess.** The network expects DARK protein and membranes. WarpTools makes bright ones unless the
   tomograms were reconstructed with `--dont_invert`; bright needs `LIGHT=1`. Open one slice (gold beads or membranes
   dark = dark contrast) or read the reconstruction command in the project record. The wrong choice still gives a mask
   that looks believable. membrain-lite prints a warning when it suspects this, but it also does so on correct data:
   **never add or drop `LIGHT` because of the warning alone** - show the user a picture. The bright tomograms made for
   template matching need `LIGHT=1`.
2. **Two or three tomograms first**, then all. Show the command with `DRY_RUN=1 ... bash "$S/scripts/membrane_run.sbatch"`:
   ```bash
   CRYOET_SBATCH_OPTS="-o <log>/membrane_%j.out" TOMOS=<processing>/reconstruction/deconv OUT=<dir>/masks [SERIES="TS_001 TS_002"] \
     [PICKS=<particles.star>] [PICKS_APIX=<A>] [NORMALIZED=1] [LIGHT=1] cryoet_submit gpu 1 00:30:00 "$S/scripts/membrane_run.sbatch"
   ```
   No GPU: `DEVICE=cpu ... cryoet_submit cpu 0 <time>`. Use the deconvolved tomograms: raw ones give many false membranes.
   Record the job id and return; do not poll.
3. **Look at the pictures (required gate).** `check.txt` names the tomograms with the least, typical and most membrane.
   Open all three PNGs (Read shows images) and tell the user what is marked correctly and what is not. Expected mistakes:
   strips along the tomogram's sides, rims of ice or round blobs, support-film edges, short lines in noisy cytoplasm.
   Contrast wrong or marks mostly false: stop, and see `references/guide.md`.
4. **Picks.** With `PICKS`, the same job writes the report: picks within each distance, next to random points at the same
   heights. Masks are reused, so picks made later only need the same command again with `PICKS=` (seconds).
   - many more picks than random inside the mask: false picks on membranes, or real membrane-bound particles. Only
     looking at them, or the averaged map, can tell.
   - look at `distance_report.png`: a narrow peak at 0 followed by a gap points to false picks on the membrane itself, and
     the gap is the natural place for a cutoff (the worked example shows one);
   - about the same as random: membranes are not a problem in this pick set. Say so; there is nothing to clean.
5. **Label, or split if the user chooses a cutoff.** The input STAR is never changed:
   ```bash
   "$CRYOET_PYTHON" "$S/scripts/membrane_tools.py" select <OUT> --picks <particles.star> --out <OUT>/<name>.star --label-only
   "$CRYOET_PYTHON" "$S/scripts/membrane_tools.py" select <OUT> --picks <particles.star> --out <OUT>/<name>.star --min-dist <A>   # or --max-dist: near a membrane
   ```
   Before removing picks on a dataset not listed in `references/guide.md`, offer the MemBrain-seg comparison there.
   Keep the removed picks as a set of their own: averaging them shows whether they were real.
6. **Report** raw counts: tomograms, pictures looked at and what was wrong in them, picks in each distance range next to
   random, the cutoff and who chose it, version, contrast, threshold. Cite MemBrain v2 (doi:10.1038/s41592-026-03178-8).

## General rules (symptom -> check)
- **A mask that looks plausible but follows no visible membrane** -> wrong contrast. Look at the picture.
- **Far too many membranes** -> raw instead of deconvolved tomograms, or noisy data: `THRESHOLD=0.9` in a new `OUT`.
- **Faint membranes missed** -> `THRESHOLD=0.5`. "Not near a membrane" never means certain: some are missed.
- **All picks near one corner, or "outside the volume"** -> wrong pick frame or pixel size: 0-1 coordinates (WarpTools
  template matching; NOT JOLT, which writes pixels) need `NORMALIZED=1`, RELION exports often need `PICKS_APIX`; centered coordinates must be converted first.
- **Picks from a refined alignment** (for example JOLT's) need tomograms reconstructed with that alignment.
- **"made with other settings"** -> one `OUT` per setting, or `OVERWRITE=1`.
- **Distances** are to the mask edge, about +-20 Å. Do not read them as a distance to the bilayer center.
- **Agreement with MemBrain-seg is not accuracy**: membrain-lite learned from its masks, mistakes included.

## References
- `references/guide.md` - what it was tested on, the MemBrain-seg comparison, training on your own data, all settings.
- `references/worked-example-empiar10499.md` - a full run on 65 tomograms with ribosome picks.
