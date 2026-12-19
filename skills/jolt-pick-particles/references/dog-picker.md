# DoG picker: 2D picks without a neural network, as input to JOLT

[dog-picker](https://github.com/jtcarrion/dog-picker) (GPL-3.0; package and command `dogpick`) finds dark blobs or
rings of a given size in every raw tilt image. CPU only, seconds per series, no training. JOLT then finds which of
those picks agree in 3D, exactly as it does with Topaz picks.

## Which 2D picker?

The user chooses; give this table and a recommendation.

| situation | start with | why |
|---|---|---|
| ribosome-like particles, raw tilts at 10 A/px, a GPU | **Topaz-Tilt generalist** (`PICKER=topaz`, default) | finds clearly more of them |
| one other particle of known size, fairly isolated | `DOG_MODE=tilt` | simplest; one size |
| hollow particle (apoferritin, capsid, chaperonin end view) | `DOG_MODE=pyramid RING="DIN/DOUT"` | a ring matches its shape |
| several sizes, or size uncertain | `DOG_MODE=pyramid BLOB="DMIN:DMAX"`, and compare with `tilt` | searches a range |
| no GPU, or a quick first look | DoG | runs on CPU |
| labeled particles and a crowded sample | fine-tuned Topaz (outside this skill) | fine-tuned Topaz clearly beats DoG in crowded cells |

- Never switch from Topaz to DoG silently because Topaz or its weights are missing: say so and ask.
- Very small targets in crowded cells, such as nucleosomes, are near chance with every picker tested. Say this before
  spending compute, and suggest template matching with controls (tm-pick-particles) for a known structure.
- `pyramid` is experimental: its options and `_dogpick*` STAR columns may change. Read columns by name.

## Install

```bash
"$S/scripts/install_dogpick.sh" --prefix <DIR>/dogpick_<commit> --dry-run       # needs a Python >= 3.10 (--python)
cryoet_submit cpu 0 00:30:00 "$S/scripts/install_dogpick.sh" --prefix <DIR>/dogpick_<commit>
```
It installs the commit tested with this skill (`scripts/versions.sh`) and prints `DOGPICK_BIN=...` for the config.
It is not on PyPI. If pip stalls on an unreachable index from a site-wide pip config, add `--ignore-pip-config`.

## Run

```bash
# one size                                                       # several sizes / rings
submit_jolt.sh all PICKER=dog DOG_MODE=tilt DIAMETER=150 ...     submit_jolt.sh all PICKER=dog DOG_MODE=pyramid BLOB=150:300 ...
```
with the usual `JPROJ= WARP_DIR= TOMO_REF= WARP_SETTINGS= TS=`. The chain is dog (CPU) -> import -> optimize -> filter.
To look at the 2D picks before using a GPU (recommended the first time), run `submit_jolt.sh dog ...` alone, check them
(below), then `submit_jolt.sh all` with the same keys. A separate JPROJ per size or picker keeps the runs comparable.

- **Size: try about 0.6x, 0.8x and 1x the true diameter on 2-3 series and compare AFTER JOLT.** Kernels smaller than
  the particle find more, on synthetic data and in our cell test (`worked-example-empiar10499.md`): at the full
  diameter most ribosomes were missed. `picks_per_tilt` far below `DOG_TOP_K` (1200) is the symptom of a size that is
  too large, or of wrong pixel size or contrast.
- **`DOG_TOP_K` is shared** by all sizes and shapes of one run, and they suppress each other. Two particle species =
  two runs with two JPROJ, not one merged STAR (nothing removes the duplicates).
- **Input is the raw, unaligned stack** in its original order, as for Topaz. Remove dark or blocked tilts first.
- **Contrast**: dark particles by default; `DOG_EXTRA="--bright"` for inverted data. Decide from the overlay: the number
  of picks does not tell you.
- **Pixel size** comes from the MRC header; pass `APIX=` if in doubt. Benchmarked only near 10 A/px; a particle should
  be about 8-30 px across.
- **Gold, carbon and membranes are not masked**, and gold scores high. Use `check_picks.py --drop-gold` after JOLT, or
  stacks with the beads removed. `DOG_EXTRA="--reject_edges"` (pyramid) only if membranes dominate.
- Size labels in the STAR are approximate: do not sort species by them.

## Check the 2D picks first

```bash
"$CRYOET_PYTHON" "$S/scripts/show_2d_picks.py" --stack <TS>.st --tlt <TS>.tlt --picks <JPROJ>/dog_picks/<TS>/<TS>_picks.star \
    --diameter-A <D> --apix <A> --out <TS>_2d.png
```
It draws the best picks on the lowest and a high tilt, next to the same picks shifted by two diameters. The real picks
should sit on particles and the shifted ones should not. A full pick budget proves nothing, because noise fills it too.

## After JOLT: select by contrast, not by FOM

Do not use Topaz's thresholds on DoG picks. In our test `FOM >= 0.4` cost almost no known particles with Topaz picks but
16-51% of them with DoG picks. Leave `MIN_FOM` unset, run the frame test, and offer a contrast cut with gold removed
(`check_picks.py --write ... --max-cz -2 --drop-gold`), showing the counts; it lost at most 2 known particles in the same test. The DoG score itself is not used in JOLT's 3D
step; it is only copied to `rlnJoltDetectorScore`.
