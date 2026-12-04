# Lessons (stated generally; symptom -> check)

1. **Dark tomograms.** Reconstructions made for RELION/M are often written with `--dont_invert` (protein dark). Warp
   TM reads the file as it is and expects bright protein. Symptom: the positive control is at chance; peaks sit in
   gaps. Check: `check_contrast.py`. Fix: bright reconstructions in a private TM folder (`recon_for_tm.sbatch`).
2. **Never write into the source processing folder.** TM writes `matching/`, `template/` and needs its own
   `reconstruction/`; a copy of the XMLs keeps the source unchanged and lets dark and bright tomograms coexist.
3. **Volume names collide.** `_corr`/`_angleid` volumes are named after the template file; two runs on the same file
   in one folder overwrite each other silently (`--override_suffix` only renames the STAR). One file name per run.
4. **Hand of EMDB maps.** Do not assume. The wrong hand of a chiral template still finds many particles (here about a
   quarter of what the right hand finds), so a working-looking result can be the wrong hand. Test on the control.
5. **Thresholds are not portable.** Calibrate on the control's precision vs score; a tutorial cut (e.g. 3) can be far
   too strict or too loose for another dataset, template or pixel size.
6. **Remove gold before counting.** Gold beads are the brightest objects; compact templates and featureless nulls
   peak on them first.
7. **Shape-only hits.** A target scoring the same as its low-pass shape at its own peaks found objects of the right
   size, not the target (common for barrel-shaped or globular complexes at 10 A/px).
8. **Measure options before adopting them** (`--whiten`, `--tophat`, finer `--subdivisions`) on the control, with a
   separate template file name per variant.
9. **Test small first.** 1-3 series, all controls; scale up only when the control passes and the target beats the
   nulls. A full-dataset search with no specific signal costs GPU-hours and produces thousands of plausible peaks.
10. **Raw counts with every fraction** (matched / labelled, peaks considered, chance).
11. **Series names contain underscores** (dates, microscope, position). Match peaks, tomograms and references by the
    full name; a first-underscore key pools series or matches nothing (N = 0, no error).
12. **Budget the angular step.** Cost ~ voxels x orientations; each finer `--subdivisions` step is 8x, halving the
    pixel size is 8x. For small targets at fine pixel size, 15 deg is often the only affordable step - estimate with
    `tm_cost.py` and say what the coarser step costs in sensitivity.
13. **Peaky templates.** Warp masks the template at 20 % of its maximum: a DNA-dominated or high-resolution map keeps
    only hot spots (here 8 % of the envelope for a 2 A nucleosome map). Low-pass it towards the tomogram resolution.
14. **Compartments are the best false-positive control** when the reference is incomplete: peaks in the wrong
    compartment are certainly false. Masks from other software are often on another grid or Z-mirrored; check by
    the fraction of known particles inside.
15. **Memory and folders at fine pixel size.** A 5 A/px lamella tomogram is ~8 GB float32; request ~12-16x that.
    Keep one TM folder per tomogram pixel size when jobs run at the same time.
16. **cuFFT size limit.** Warp pads the whole tomogram for matching; above ~2^31 voxels after padding (e.g.
    1606x1606x803 at 5 A/px -> 1620x1620x840) every worker dies with `CUFFT_INTERNAL_ERROR` and Warp restarts it
    forever - no output, the whole walltime burnt. Check with `tm_cost.py --tomo` (exit 3); use a coarser pixel size
    or a Z-cropped reconstruction. `tm_run.sbatch` refuses such tomograms and stops a run after `MAX_CRASHES` worker
    crashes.
17. **Never edit a skill's scripts while its jobs run** (bash reads scripts as it goes). Installed plugins are copies;
    when testing from a checkout, run jobs from a frozen copy.
18. **Batched FFT limit (`CUFFT_EXEC_FAILED`).** Passing the 2^31 check is not enough: Warp transforms `--batch_angles`
    (8) orientations together over the whole padded tomogram. 7.84 A/px (1024x1024x540 padded, x 8 = 4.5 G) crashed on
    the first FFT on two different nodes, with two templates; `--batch_angles 4` ran at the same speed per orientation.
    Do not blame the node first: isolate by swapping one factor at a time (tomogram vs template vs node).
19. **A C2 search failed where C1 worked (nucleosomes, unexplained).** The C2-aligned copy of the refined map (rotation
    search: 0.979 cc to the C1 map vs 0.861 for its mirror; dyad on z, self-cc 0.87 after 180 deg about z) searched with
    `--symmetry C2` found 6-10/412 refined positions at 1xN, at 10 and 7.84 A/px, 15 and 7.5 deg, while the C1 map at
    10 A/15 deg found 59/412 (mirror 29). Re-centring the labels on the map's core did not rescue it. Warp's C2 angle set
    (RELION HEALPix, 2304 vs 4608 at order 2) covers all orientations only if the symmetry composes on one side of the
    rotation (gaps up to 94 deg on the other side), so the reduction is the leading suspect; a C1 run of the C2-aligned
    map is the test. Until settled: validate any Cn search against C1 (SKILL.md General rules).
