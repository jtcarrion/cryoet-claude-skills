# Changelog

Versions follow [semantic versioning](https://semver.org). Claude Code updates an installed plugin only when `version` in
`.claude-plugin/plugin.json` changes, so every release raises it.

## 0.2.0

Five new skills, from getting the data to picking. Existing configs and projects keep working.

**New skills**
- `empiar-download`: survey an EMPIAR entry, choose the files a run needs, download them with a resumable job and check them.
- `pick-particles`: a guide to choosing a picking route for your particle.
- `jolt-pick-particles`: 2D picks (Topaz-Tilt, your own fine-tuned weights, or the DoG picker) and joint 3D optimization with
  JOLT (pre-release).
- `tm-pick-particles`: WarpTools template matching with positive and null controls.
- `membrane-segment`: fast membrane masks with membrain-lite, and the distance of every pick to the nearest membrane.

**Changed**
- `cryoet-workflow` knows the new stages: setup, status check, pipeline plan and project record.
- `relion-refine`: the export script accepts 0-1 template-matching coordinates (`NORMALIZED_COORDS=1`).
- Download jobs can use their own Slurm partition.
- US English spelling throughout.

**New config keys, all optional:** `SLURM_TRANSFER_PARTITION`, `SLURM_TRANSFER_ACCOUNT`, `EMPIAR_CACHE_DIR`, `JOLT_ENV`,
`JOLT_WEIGHTS`, `JOLT_REPO`, `JOLT_TOPAZ_BIN`, `DOGPICK_BIN`, `MEMBRAIN_LITE_BIN`. `JOLT_ENABLED="yes"` now also needs `JOLT_ENV`
(or `jolt` on the PATH).

**Updating:** see the README. If you installed 0.2.0 before this release was tagged, uninstall and reinstall the plugin once.

## 0.1.1

- `chimerax-figures`: fixed the surface specification in generated scripts.
- `chimerax-figures`: contour levels from the calc_level_ChimeraX network by default; M's denoised map recommended for display.
- `teamtomo-preprocess`: installs a tested teamtomo-workflows commit by default.

## 0.1.0

- First release.
