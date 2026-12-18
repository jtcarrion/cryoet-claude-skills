# Worked example: nucleosomes in Chlamydomonas lamellae (EMPIAR-11830 / CZI portal 10302) - a hard case

Inputs (public): tilt series at 1.96 A/px (tomograms 4096x4096x2048), published nucleosome positions (Kelley et al.
2025; INCOMPLETE, ~350-415 per tomogram), nucleoplasm masks (portal frame = Z-mirrored on Warp tomograms), a RELION
map refined from those particles (7.84 A/px, ~19 A) as template, EMD-19906 as an independent template. No gold.
Three tomograms, 10 A/px, 15 deg (`--subdivisions 2`, the only step that fitted 4 GPU-h), 20,000 peaks, 80 A peak
distance (the labels' nearest-neighbour p1).

- **Contrast:** no gold, so the tail test was UNCLEAR; the known positions decided (Welch t +10 to +16: BRIGHT).
- **Recall of 1,166 published positions within 40 A** (template / its mirror / shape null / cylinder; shifted-label
  chance): top 1xN 153 / 83 / 83 / 13 (chance 5); top 8xN 499 / 320 / 303 / 104 (chance 34).
- **Mirror is the decisive null** (same envelope, other hand): it loses in every tomogram; EMD-19906 also prefers one
  hand (mirrored: 47/414 vs 11/414 at 1xN) - EMDB maps needed mirroring on these Warp tomograms.
- **Orientations** of matched particles agree with the RELION angles within 30 deg for 106/361 (shuffled 6/361).
- **But not a picker:** scores have no tail (3 peaks above 2.5); 715 of 1,770 peaks above 2 lie outside the nucleus
  (mask 27 % of the volume); the shape null enriches the nucleus as much as the template.
- Reading: TM detects nucleosome-specific signal at 10 A/px, yet no threshold gives a usable set. Recall is optimistic
  (template averaged from the same particles; labels may come from template matching).
- **5 A/px failed** for a size reason, not a biological one: Warp padded 1606x1606x803 to 1620x1620x840 (> 2^31
  voxels) and crash-looped on CUFFT_INTERNAL_ERROR (`tm_cost.py` now refuses it). 7.84 A/px (1024x1024x512) fits.
- **7.84 A/px (C1, 15 deg, Position_5, 414 published; batch_angles 4 set automatically):** template / mirror recall
  at 1xN 52 / 25, at 8xN 152 / 88 (shifted chance 3 and 10); 10 A on the same tomogram: 62 / 30 and 191 / 120.
  Paired template - mirror at the template's peaks +0.30 (491/500; 10 A: +0.16); orientations within 30 deg 26/113
  (10 A: 45/142); peaks above 2 outside the nucleus 338/861 (10 A: 183/507). Finer pixels sharpened the hand
  contrast but did not raise recall or cut false positives: pixel size is not the lever here (template ~19 A).
- **A C2-aligned copy of the map failed** (4-10/412 with C1 or C2) for an unknown reason - lessons 19.
