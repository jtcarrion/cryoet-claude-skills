# Worked example: EMPIAR-10499 (M. pneumoniae cells, 10 A/px tomograms), one tomogram

Public inputs: EMPIAR-10499 tilt series; published ribosome positions (EMPIAR-11843) as the positive control;
EMD-11650 (70S from these data) as the control template; EMD-17425 (in-cell GroEL14, C7) as the target.

- **Contrast:** the project's tomograms were reconstructed with `--dont_invert` for RELION/M: `check_contrast.py` said
  DARK (gold tail -17.6 SD, 927 voxels below -8 SD vs 58 above). Bright 10 A/px reconstructions were made in a private
  TM folder: BRIGHT (+17.6 SD; known ribosomes +0.38 SD above random).
- **Positive control (70S, C1, diameter 280 A, 7.5 deg):** top-482 peaks vs 482 published ribosomes within 50 A:
  EMD-11650 mirrored to the tomogram hand 358/482 (74 %), as deposited 90/482 (19 %); chance 2/482. So EMDB maps
  needed mirroring on these Warp tomograms, and the set-up works.
- **Target (GroEL, C7, diameter 160 A):** after removing gold and known ribosomes, neither hand gave peaks above 3;
  the cylinder null gave 906 above 3 (mostly gold-adjacent and dense debris). At the target's top-50 peaks the
  target and its 40 A shape null scored the same (1.85 vs 1.85, target higher in 21/50): no detail-specific signal.
  `--whiten` changed nothing on this build.
- **Reading:** negative for GroEL at 10 A/px in this tomogram, with the caveat that an ~800 kDa barrel carries
  little detail beyond its envelope at this pixel size. Not expanded to the other tomograms. A sensitivity test
  (planted copies) or finer pixel size would be needed to call GroEL absent.
- Compute (one A100, 7.5 deg, 652x630x340 voxels): about 20 min per C1 template (70S) and about 3 min per C7 template
  (GroEL) per tomogram.
