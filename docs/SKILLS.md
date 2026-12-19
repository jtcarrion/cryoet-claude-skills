# The skills in detail

[Back to the README](../README.md)

You don't need to learn these names: ask Claude for what you want and the right skill is used. To call one yourself, type
its full name, for example `/cryoet-skills:relion-refine`. Skills whose software you don't have are skipped; ask
**"what can I run here?"** to see which ones are ready.

## Start here

| skill | what it does | needs |
|---|---|---|
| `cryoet-workflow` | **Start here.** Sets up your config, reports which stages can run on your machine, plans the pipeline with you and runs each stage in a subagent | - |

## Data and preprocessing

| skill | what it does | needs |
|---|---|---|
| `empiar-download` | Survey an EMPIAR entry (API, exact-byte manifest, mdoc and header checks, written inventory), select the files a run needs, download them with a resumable transfer job, verify size and content (EBI can write error text into files) and re-fetch damaged files; deposited annotations fenced off as blind ground truth | curl, rsync (a data-transfer partition if your site has one) |
| `warptools-preprocess` | WarpTools 2.0: motion/CTF, import, alignment (etomo patches/fiducials, AreTomo3, imported alignments), defocus-hand check, tilt-series CTF, reconstruction; several alignment arms side by side | WarpTools (+ IMOD / AreTomo3 for those aligners) |
| `teamtomo-preprocess` | [teamtomo-workflows](https://github.com/jtcarrion/teamtomo-workflows): tomograms from Warp XMLs, or TeamTomo alignment + CTF + reconstruction written back as a Warp arm | teamtomo-workflows env |

## Particle picking

`pick-particles` helps you choose. JOLT (pre-release) is the recommended route for abundant targets, and template matching
for a specific known structure. You can also bring a coordinate STAR from any other picker.

| skill | what it does | needs |
|---|---|---|
| `pick-particles` | **Not sure how to pick?** Recommends a route for your particle (JOLT, template matching or another picker), explains picking in 2D on tilt images, Topaz versus DoG and the pretrained weights, then hands over | - |
| `jolt-pick-particles` | [JOLT](https://github.com/jtcarrion/jolt): 2D picks on the raw tilts (Topaz-Tilt weights, your own fine-tuned weights, or the [DoG picker](https://github.com/jtcarrion/dog-picker)), joint 3D particle + tilt-series optimization, frame and contrast checks, FOM / gold selection, hand-off to export (pre-release) | JOLT (`install_jolt.sh`), WarpTools |
| `tm-pick-particles` | WarpTools template matching for a known structure, with controls: contrast check, positive control and hand, shape/cylinder null templates, scoring with raw counts, threshold and export | WarpTools 2.0 |

## Refinement

| skill | what it does | needs |
|---|---|---|
| `relion-refine` | `ts_export_particles --2d` and RELION 5 gold-standard auto-refine: preflight, reference/mask prep, RAM/scratch sizing, monitoring, postprocess with an honest FSC readout | RELION 5, WarpTools |
| `m-refine` | M (MTools/MCore) multi-particle refinement on a cloned population, staged by round, with audit and overfitting checks | WarpTools/M build |

## Membrane segmentation

| skill | what it does | needs |
|---|---|---|
| `membrane-segment` | Fast membrane masks for a whole dataset with [membrain-lite](https://github.com/jtcarrion/membrain-lite), a required look at the pictures, and the distance of every pick to the nearest membrane, next to chance; labels or splits pick sets, removes nothing by itself | membrain-lite (`install_membrain_lite.sh`) |

## Heterogeneity analysis

| skill | what it does | needs |
|---|---|---|
| `tomodrgn-run` | [tomoDRGN](https://github.com/bpowell122/tomodrgn) VAE training, k-means analysis, class review, selections mapped back to RELION/Warp | tomoDRGN |

## Figure generation

| skill | what it does | needs |
|---|---|---|
| `chimerax-figures` | ChimeraX `.cxc` scripts + map bundles: single maps, local-resolution coloring, side-by-side comparisons, model + ligand close-ups; configurable style | ChimeraX (local is fine); optional [calc_level_ChimeraX](https://github.com/mariacarreira/calc_level_ChimeraX) |
