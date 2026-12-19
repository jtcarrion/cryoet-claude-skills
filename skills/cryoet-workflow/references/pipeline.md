# Stage graph and decision points

| stage (skill) | needs | produces | typical compute | optional? |
|---|---|---|---|---|
| empiar-download | an EMPIAR id (+ destination, quota) | inventory, exact-byte manifest, selected files downloaded and verified; deposited annotations fenced off as blind ground truth | CPU transfer job; hours for 10s-100s GB | yes (public data only) |
| warptools-preprocess | movies or stacks, mdocs, gain ref, pixel size, dose | Warp project: motion/CTF, aligned tilt series, CTF, tomograms | GPU; hours per 50-100 series | core |
| teamtomo-preprocess | a Warp project (XMLs) or raw tilt series | tomograms from Warp XMLs, or TeamTomo alignments written back as a Warp arm | multi-GPU, 1 job | yes (TEAMTOMO_REPO) |
| picking: jolt-pick-particles | Warp project (raw tilts + alignment), Topaz-Tilt weights or the DoG picker | 3D particle STAR (Warp frame) + optional refined alignment arm | 1 GPU, minutes per series | yes (JOLT); otherwise picks are user-supplied |
| picking: tm-pick-particles | Warp project with CTF, target map (+ a positive-control species) | bright TM tomograms, TM peaks + score volumes, thresholded STAR (0-1 coords) | GPU; minutes per tomogram per template | yes (WarpTools); else external STAR |
| membrane-segment | deconvolved tomograms, optionally a particle STAR of the same arm | membrane masks + pictures, pick-to-membrane distances, labeled or split pick sets | 1 GPU, minutes per dataset (CPU possible) | yes (MEMBRAIN_LITE_BIN) |
| relion-refine | Warp project, particle STAR, reference, mask | particle series, Refine3D dir, half maps, postprocess, FSC | multi-GPU, hours-days | core |
| tomodrgn-run | export with `--dont_premultiply`, a consensus refinement | VAE, k-means classes, selection STARs | 1 GPU, hours | yes (TOMODRGN_ENV) |
| m-refine | a RELION refinement + its Warp project | cloned M population, per-round half maps, refined geometry/CTF | multi-GPU, hours per round | yes (MCore) |
| chimerax-figures | maps (+ half maps, locres, models) | .cxc + bundle to open in ChimeraX | none (local render) | yes |

Decision points the director must put to the user (not decide silently):
0. **What to download** (empiar-download) - which tiers (frames / tilt stacks / mdocs / gain / annotations), where,
   and whether it fits the quota; never submit the transfer before the user approves the size and destination.
1. **Alignment method** (fiducial / patch / AreTomo / TeamTomo) - gold beads present? compare arms on a few series first.
2. **Defocus hand** - after alignment, before CTF (`ts_defocus_hand --check`).
3. **Particle source** - JOLT picks (2D picker: Topaz or DoG; thresholds shown with counts; keep or adopt JOLT's refined alignment) or a given STAR
   (pixel size, frame); either way sanity-check positions on a tomogram (density at picks vs random/mirrored).
   If picks may sit on membranes, offer membrane-segment: it labels them; the user picks any cutoff after seeing the counts.
4. **Reference** - external EMDB map (low-pass, correct box/pixel, `--firstiter_cc`) or de novo.
5. **Map hand vs. reference/model** - after the first good refinement; record in `decisions`.
6. **tomoDRGN classes to keep** - the user chooses from the class-review aid; never auto-select.
7. **When to stop M rounds** - a round that does not improve the fixed-mask FSC, or whose cross-FSC suggests
   overfitting, ends the schedule.
Validate the chain on 2-3 tilt series before committing a full dataset.
