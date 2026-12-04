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
- **7.84 A/px with C2 symmetry failed for two technical reasons, not a biological one.** (1) Warp's batched FFT
  (`--batch_angles` 8 over the whole padded tomogram) crashed with `CUFFT_EXEC_FAILED`; `--batch_angles 4` ran.
  (2) The C2 search with a correctly aligned map recovered ~chance (6/412 at 1xN; C1 at 10 A: 59/412), at 15 and 7.5
  deg (lessons 19). So no pixel-size or angular-step comparison exists yet; the next test is C1 at 7.84 A.
