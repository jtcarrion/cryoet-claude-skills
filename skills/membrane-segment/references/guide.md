# membrain-lite: limits, checks and settings

The package's own documentation (method, benchmark, license notes) is at https://github.com/jtcarrion/membrain-lite
(`README.md`, `docs/report.md`, `THIRD_PARTY.md`), also in `<install>/src`. Read it there rather than from memory.

## What it is and what it was tested on
A small 3D U-Net (weights included, public domain) that learned from MemBrain-seg masks of *Dictyostelium* lamellae
(EMPIAR-13391). It works at 20 Å per voxel; any input up to 20 Å is resampled, and the pixel size is read from the header.

| data | what to expect |
|---|---|
| EMPIAR-13391, 3 degree tilt steps (its own kind of data) | closest to MemBrain-seg |
| EMPIAR-13391, 10 degree steps (noisy) | too many marks, many false |
| EMPIAR-10499, whole *M. pneumoniae* cells | cell membranes found well; also marks support-film edges and blobs. Good for looking; compare with MemBrain-seg before removing picks |
| anything else | unknown: look, then compare |

Weak spots: tomograms with almost no membrane, ice crystals, support-film edges, coarse tilt steps.

## Comparison with MemBrain-seg (before picks are removed on new data)
Optional, and the user decides. It needs a MemBrain-seg installation (https://github.com/teamtomo/membrain-seg), which this
skill does not provide. Segment 2-3 tomograms with it, including a sparse one, then:
```
# pairs.csv
tomogram,mask,split
<deconv>/TS_001.mrc,<membrain>/TS_001_mask.mrc,test
```
`"$MEMBRAIN_LITE_BIN" score --pairs pairs.csv [--light] --out scores.csv` (as a job). Read two columns: `near150_right`
(how much of the space called "near a membrane" is right) and `near150_found` (how much of it is found). Both above
about 0.8 is a reasonable level for splitting picks. That is a rule of thumb from the package's author, not a validated
limit, and it measures agreement with another network, not the truth.

## Own data: training
If the comparison fails, training on 6-14 tomograms with masks made by MemBrain-seg or by hand takes minutes on a GPU:
`"$MEMBRAIN_LITE_BIN" train --pairs pairs.csv --out <dir>` (rows need `train` and `test`; split by tomogram, never by
patch). Use the result with `"$MEMBRAIN_LITE_BIN" segment ... --weights <dir>/weights.npz`. Include the sparse and noisy
tomograms: that is where it fails. `membrane_run.sbatch` always uses the bundled weights.

## Settings of membrane_run.sbatch
| variable | meaning |
|---|---|
| `TOMOS`, `OUT` | folder (or quoted glob) of deconvolved tomograms; output folder, one per set and settings |
| `SERIES` | only these tilt series |
| `PICKS`, `PICKS_APIX`, `NORMALIZED=1` | picks; their pixel size if not the tomogram's; 0-1 coordinates |
| `LIGHT=1` | bright density |
| `THRESHOLD` | default 0.7. 0.9 = fewer false marks, 0.5 = fewer missed membranes |
| `ZRANGE="Z0 Z1"` | only these slices; the mask still covers the full volume |
| `APIX` | pixel size, when the header is wrong or empty |
| `FULL_RES=1`, `PROB=1` | also write the mask on the input grid, or the probability map |
| `DEVICE=cpu` | no GPU |
| `OVERWRITE=1` | redo finished tomograms |

Finished tomograms are skipped, so a stopped job continues with the same command. Two jobs must not share an `OUT`.

## Names and frames
- Picks and tomograms are matched by name: `TS_001.tomostar` goes with `TS_001.mrc` or `TS_001_10.00Apx.mrc`.
- Coordinates count in pixels from the corner of the full tomogram. JOLT's particle STAR files in the Warp frame can be
  used as they are.
- The mask covers the full volume, so no offset is ever needed.
