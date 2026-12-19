# Controls for template matching, and how to read them

A TM score is a correlation after normalisation; many things score: gold, membrane edges, any dense blob of about the
right size. Every claim needs a control that the target must beat.

| control | made by | answers | read |
|---|---|---|---|
| positive control (a species with known positions in the same tomograms) | `make_templates.py` on its map; known STAR | does TM work on this data (contrast, pixel size, CTF, hand)? where is a sensible threshold? | `score_tm.py --positive`: precision / recall of the top-N peaks vs chance, raw counts |
| mirrored template | `make_templates.py` (`_mirror`) | which hand the EMDB maps need on these tomograms | the hand with the clearly higher control precision wins; apply it to all EMDB templates |
| shape null (`_shape`, low-pass 40 A) | `make_templates.py` | is it the molecular detail that scores, or only the envelope? | at the target's own peaks the target must score above its shape null in most (paired, `cross_scores.py`) |
| cylinder null (`_cyl`) | `make_templates.py` | how much does a featureless object of that size score? | the target needs more high peaks than the cylinder (gold usually dominates the cylinder's) |
| shifted reference | `score_tm.py` (`--shift-A`, default 150) | chance level that keeps crowding and compartments | recall must be far above the shifted reference's |
| random positions | `score_tm.py` / `cross_scores.py` (inside the mask with `--restrict-mask`) | uniform chance level | every recall/precision is quoted next to it |
| compartment mask | `--mask '<dir>/{ts}.mrc'` (`--mask-flip-z` if Z-mirrored) | certain false positives: peaks where the target cannot be | outside counts per threshold; fraction inside vs the mask's volume fraction |
| exclusion of known species | `--exclude` | are the target's peaks just the control species? | count peaks after removing known particles |

Incomplete references (published subsets, hand-picked series): unmatched peaks may be real particles, so precision
is only a lower bound. Read recall as a function of peaks taken (0.5-8 x the reference count) against the shifted
reference, and take the false-positive rate from peaks outside a compartment mask. When the target is its own control
(the only known positions are the target's), recall is optimistic if the template was averaged from those particles or
the positions came from template matching: state it, and prefer an independently derived template (EMDB, another
dataset) as a second arm. With refined angles for the known particles, the TM angles of matched peaks can also be
compared with them (agreement beyond random supports real detection) - not automated here.

Reading a negative: "no peaks beyond the nulls" means TM at this pixel size and angular step does not detect the
target here. It does not mean the target is absent: the detail available at the tomogram pixel size and the target's
size limit sensitivity. To measure sensitivity, plant copies of the template (scaled to the tomogram's density
contrast, with the missing wedge applied) into a tomogram and re-run TM: the fraction re-found above the threshold is
the detection rate. Do the same with the positive-control species to calibrate the planting.

Reading a positive: peaks beyond the nulls are candidates. Confirm with subtomogram averaging: the class or refined
map of the selected peaks must show features of the target that the template's low-pass shape lacks (for example
symmetry that was not imposed), and a random-position set of the same size must not.
