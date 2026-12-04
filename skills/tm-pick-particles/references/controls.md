# Controls for template matching, and how to read them

A TM score is a correlation after normalisation; many things score: gold, membrane edges, any dense blob of about the
right size. Every claim needs a control that the target must beat.

| control | made by | answers | read |
|---|---|---|---|
| positive control (a species with known positions in the same tomograms) | `make_templates.py` on its map; known STAR | does TM work on this data (contrast, pixel size, CTF, hand)? where is a sensible threshold? | `score_tm.py --positive`: precision / recall of the top-N peaks vs chance, raw counts |
| mirrored template | `make_templates.py` (`_mirror`) | which hand the EMDB maps need on these tomograms | the hand with the clearly higher control precision wins; apply it to all EMDB templates |
| shape null (`_shape`, low-pass 40 A) | `make_templates.py` | is it the molecular detail that scores, or only the envelope? | at the target's own peaks the target must score above its shape null in most (paired, `cross_scores.py`) |
| cylinder null (`_cyl`) | `make_templates.py` | how much does a featureless object of that size score? | the target needs more high peaks than the cylinder (gold usually dominates the cylinder's) |
| random positions | `score_tm.py` / `cross_scores.py` | chance level | every precision is quoted next to it |
| exclusion of known species | `--exclude` | are the target's peaks just the control species? | count peaks after removing known particles |

Reading a negative: "no peaks beyond the nulls" means TM at this pixel size and angular step does not detect the
target here. It does not mean the target is absent: the detail available at the tomogram pixel size and the target's
size limit sensitivity. To measure sensitivity, plant copies of the template (scaled to the tomogram's density
contrast, with the missing wedge applied) into a tomogram and re-run TM: the fraction re-found above the threshold is
the detection rate. Do the same with the positive-control species to calibrate the planting.

Reading a positive: peaks beyond the nulls are candidates. Confirm with subtomogram averaging: the class or refined
map of the selected peaks must show features of the target that the template's low-pass shape lacks (for example
symmetry that was not imposed), and a random-position set of the same size must not.
