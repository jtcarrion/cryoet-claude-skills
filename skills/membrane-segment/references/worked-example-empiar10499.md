# Worked example: EMPIAR-10499, 65 tomograms, ribosome picks

Whole *M. pneumoniae* cells, deconvolved WarpTools tomograms at 10 Å per voxel (652 x 630 x 340), reconstructed with
`--dont_invert` (dark density, so no `LIGHT`). Picks: 54,642 positions from JOLT (score >= 0.4, gold removed), pixels, used as
they are. membrain-lite v0.1.0 (`18e526c`), threshold 0.7, one A100, 8 CPUs.

```bash
TOMOS=<warp>/warp_tiltseries/reconstruction/deconv OUT=<project>/membranes/masks PICKS=<picks.star> \
  cryoet_submit gpu 1 00:30:00 "$S/scripts/membrane_run.sbatch"
```

| step | result |
|---|---|
| install (CPU job) | 4 min with `--torch-index https://download.pytorch.org/whl/cu126`; from PyPI at about 1 MB/s it did not finish in an hour |
| masks, pictures and distances | 71 s for 65 tomograms; whole job 84 s |
| without a GPU | 32 s for one tomogram on 8 cores |
| volume marked | 0.19 % (least), 1.28 % (median), 2.24 % (most) |

**Pictures.** The three named in `check.txt` were opened. The cell membranes were followed closely. False or doubtful marks:
short lines inside the cytoplasm, a filament bundle, strips at the sides of the tomogram, the rim of a round blob.

**Distances**

| within (Å) | picks | random points |
|---|---|---|
| 0 (inside the mask) | 3,118 (5.7 %) | 2.4 % |
| 50 | 4,381 (8.0 %) | 5.3 % |
| 100 | 4,842 (8.9 %) | 8.8 % |
| 150 | 6,018 (11.0 %) | 12.5 % |

A narrow peak at the membrane, then a gap from 50 to 100 Å, then a flat level. That shape suggests false picks on the
membrane itself: a ribosome's center cannot come much closer than its radius (about 125 Å) without touching it.

**Were they real?** Two checks, each with its own weakness (the published set may have been cleaned near membranes; the
final set comes from these same picks, after classification and refinement):

| distance to a membrane | within 50 Å of a published ribosome | in our final refined set |
|---|---|---|
| 0 | 74 of 3,118 (2.4 %) | 15 of 3,118 (0.5 %) |
| 0-50 Å | 18 of 1,263 (1.4 %) | 6 of 1,263 (0.5 %) |
| 50-150 Å | 454 of 1,637 (27.7 %) | 549 of 1,637 (33.5 %) |
| 150-500 Å | 2,566 of 9,588 (26.8 %) | 3,034 of 9,588 (31.6 %) |
| more than 500 Å | 10,979 of 39,036 (28.1 %) | 14,144 of 39,036 (36.2 %) |

(Published positions shifted by 280 Å as a control: 0.2-1.0 % in every row.)

**What it means.** Here `--min-dist 50` would have removed 4,381 picks (8 %) and lost 21 of the 17,748 that reached the final
set. A wider cutoff would have cost real ribosomes: from 50 Å outward the picks are as good as anywhere else. This holds for
cytoplasmic ribosomes of this size in this dataset. A membrane protein or ER-bound ribosomes would look the opposite way, so
make the same table with your own picks and choose the cutoff from the gap in `distance_report.png`.
