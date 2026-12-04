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
