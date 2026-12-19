# Coordinate frames, the mirror check, and adopting JOLT's refined alignment

<!-- TODO(jolt-preprint) -->

## Frames

Reconstructions of the same tilt series by different packages do not share one 3D frame:

| frame | who | relation |
|---|---|---|
| JOLT internal / IMOD (`tilt` + `clip rotx`) / TeamTomo / CZI portal | JOLT computes here | reference hand |
| Warp (`ts_reconstruct`) | WarpTools tomograms, `ts_export_particles` | **mirrored in Z**: Warp projects with the opposite tilt sign and centers the volume at D/2 |

- Released JOLT writes particle STARs **in the Warp frame by default** (`joint_optimize --output_frame warp`), with
  exact sub-voxel centers from each series' Warp XML. These go straight onto Warp tomograms and into
  `ts_export_particles --coords_angpix <tilt-stack A/px>` - **no mirror**. `run_status.json` records the frame
  (`output_frame.name`); `jolt_status.py` prints it.
- `--output_frame teamtomo` gives the IMOD/TeamTomo hand: right for TeamTomo or rotated-IMOD tomograms, Z-mirrored
  on Warp tomograms.
- **Research-era JOLT outputs** (the pre-release `batch_sinkhorn.py` pipeline, `BA_residual_filtered_3d.star`)
  are in the IMOD hand: on Warp tomograms apply `z -> NZ - z` (exact: `z -> (NZ - 0.45) - z` plus sub-voxel x/y
  offsets, immaterial at 50 A scoring radii and absorbed by a refinement's offset search). Never apply that mirror
  to released-JOLT output: you would mirror it twice.
- If you get the frame wrong nothing errors: export works, refinement runs, the map is junk or never converges.
  So test it.

## The mirror check (`check_picks.py`, frame test)

Measures local density contrast ((core mean - shell mean) / shell std, core 0.4 D, shell 0.6-0.9 D) at a sample of
picks, at random positions, and at the picks mirrored in Z, in Y and in both, each z-scored against the random
positions of the same tomogram. Picks in the right frame are clearly darker (protein) than random and than every
mirrored copy; if a mirrored copy wins, apply that mirror (or re-run with the right `--output_frame`). This test
cleanly separated the correct from the mirrored frame on real in-cell data, with no reference needed.

- Run it on 3-5 tomograms before exporting anything (`--max-tomos 5`, a few hundred picks each: seconds).
- Inconclusive (nothing beats random): wrong tomogram (another alignment arm or pixel size), wrong
  `--coords-angpix`, wrong `--diameter-A`, bright-protein tomograms (`--protein-bright`), or simply bad picks.
- Points near mid-thickness move little under a Z mirror, so the Z-mirror arm is never as bad as random; the margin
  between as-is and the best mirror is what matters.
- A **map hand** question is different: a refined map can be mirrored relative to a published map even with
  correctly placed particles (it depends on the reconstruction conventions upstream). That is decided after
  refinement (relion-refine), not here.

## Adopting JOLT's refined alignment (or keeping the original)

`joint_optimize` refines the per-tilt shifts (not tilt angles, not the tilt axis) and writes
`joint_optimize/<TS>/<TS>.xf` + `<TS>.tlt` in the layout `ts_import_alignments` reads. Decision: compare, do not
assume.

1. **Which alignment do the particles belong to?** JOLT's 3D positions are fitted together with the refined shifts,
   so they match the REFINED alignment. With `--freeze_alignments` (or shift changes well below a pixel, see
   `jolt_status.py` `max_shift_px`) refined = original and the particles can be exported from the original folder.
   If tilts moved by pixels, exporting from the original folder is slightly inconsistent (the whole tomogram can
   shift by several voxels); either adopt the refined alignment (2) or re-run with `--freeze_alignments` to get
   particles for the original alignment. Keeping the original is the conservative default for a first refinement.
2. **Adopt JOLT's alignment, direct route (recommended)**: `WRITE_XML=1`, then `jolt_to_warp.sbatch` (SKILL.md step 7).
   JOLT copies each Warp XML and changes only the per-tilt alignment, so dose, defocus hand and deselected tilts are
   kept and `ts_defocus_hand` is not needed again. `ts_ctf` is: the defocus fit depends on the geometry. Run
   `ts_autolevel`, if you use it, before JOLT. Name the series (`--input_data`) in EVERY Warp command on this folder.
   A series is missing from `warp_xml/` when its bundle adjustment failed; leave it out or use its original alignment.
   **Other route**, for a separate Warp arm or non-Warp tools (never overwrite the original): warptools-preprocess
   `--method import --alignments <JPROJ>/joint_optimize --alignment-angpix <tilt-stack A/px> --variant <name>`,
   then `ts_ctf` (mandatory: the defocus fit depends on the geometry) and `ts_reconstruct`, and export the particles
   from that arm.
   **Local alignments** (`GridMovementX/Y`, `GridVolumeWarp` from M or local AreTomo) are ignored by JOLT's projection:
   use `FREEZE=1` on such projects and do not put new global shifts under old local grids.
3. **Compare** on a few series: tomogram/bead sharpness, CTF fit resolution, and above all the refined map from the
   same particle set exported from each arm (relion-refine). IMOD residuals across methods are not comparable.
4. Checks before importing: the `.xf` row order must be the stack order (released JOLT keeps the input row order;
   the research code wrote ascending-tilt rows, which `ts_import_alignments` silently pairs with the wrong tilts on a
   descending stack) - compare the first/last `.tlt` lines with the stack's. Tilts deselected in Warp are left out
   of both files, so Warp keeps them deselected. Series without a refined `.xf` (bundle adjustment failed) keep
   their previous alignment and appear in Warp's `failed_items.json`.

Record the choice in the project record (`decisions[]`: what = "JOLT alignment", choice = keep | adopt:<arm>,
evidence = the comparison).


## Which alignment JOLT starts from

Default: the `.xf` beside each raw stack. `XF_PATH='<dir>/{ts}/{ts}.xf'` names other `.xf` files. `XML_PATH=<dir>` reads the
alignment from Warp XMLs (Warp, M or MissAlignment); use it when the XMLs are newer than the `.xf` files. Never both, and
read the `alignment:` line that import prints. JOLT older than `ac44279` took `XML_PATH` without the alignment, so re-run
`import` when a project moves to a newer version.

## Warp-frame z center and the XML thickness placeholder

JOLT's `warp` output frame takes the volume center from the tilt series' Warp XML (`ImageDimensionsAngstrom`,
`DimensionsAngstrom`). WarpTools writes `DimensionsAngstrom` Z as a **placeholder (1 A)** and leaves it there after
`ts_reconstruct`; only some later steps (e.g. M) fill in the real thickness. JOLT versions without the fix then put
the warp z center at ~0 instead of ~NZ/2, so every particle is offset by about half the tomogram thickness.

- **Symptom:** `check_picks.py` says INCONCLUSIVE with most picks "too close to the edge to measure"; Z of the picks
  spans about -NZ/2..+NZ/2; recall against known particles is ~0.
- **Check:** `jolt_status.py` flags it ("warp z center ..., expected ~NZ/2"); `run_status.json`
  `output_frame.center_out_xyz[2]` should be ~NZ/2.
- **Fix:** use JOLT >= `bc79f4d` (PR #13): `import` / `joint_optimize` take the tomogram size from the WarpTools
  tilt-series `.settings` (`--warp_settings`, auto-detected in the Warp project folder and recorded in `jolt.yaml`;
  the skill passes `WARP_SETTINGS=<warp>/warp_tiltseries.settings` when given). On older JOLT, shift the output z by
  `NZ/2 - center_out_xyz[2]` (a constant; x, y and the z flip are unaffected), then re-run `check_picks.py`.
  End-to-end test (EMPIAR-10499, 6 series): before the shift recall within 50 A was 1/2,813; after +170 voxels,
  1,975/2,813 (70.2%; shifted control 47) with FRAME OK.
