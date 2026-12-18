# Worked example: EMPIAR-10988 (public)

S. pombe cryo-FIB lamellae, defocus-only (DEF) and Volta phase plate (VPP) cryo-ET, with DeePiCt annotations
(de Teresa-Trueba et al., Nature Methods 2023; bioRxiv 10.1101/2022.04.12.488077). Goal of the run: raw frames for a
WarpTools pipeline, deposited ribosome/FAS coordinates kept as blind ground truth.

## What exploration found

- API: "305.5 GB" (GiB). Manifest: 1,284 files, 327.98 GB. Six imagesets: per condition frames (TIF, 10 frames
  per tilt), Warp-made `.st` stacks + etomo `.xf`/`.rawtlt` + modified mdocs, bin-4 IMOD tomograms, and labels.
- Tiers: **≈ 62 % of the entry is float32 label volumes**; frames + gain + mdocs + alignments + particle CSVs
  ≈ 52 GB. Two deposited tomograms were added as a geometry reference.
- `mdoc_summary.py`: 20 series, dose-symmetric ±50° in 2° steps (one series offset to −42…+58); `renamed`
  for every series (SubFramePath holds original Windows/.mrc names); modified mdocs drop up to 20 of 51 tilts.
- One series had an `.xf` with 42 rows for 41 tilts (`MISMATCH`).
- Gain references: the README said one VPP reference covers series 5–9, but its file name says 5–8. The mdoc
  dates showed two sessions (April vs July), which settled it: the README was right.
- `mrc_headers.py`: two deposited tomograms with header pixel size 1.0, label volumes with 0, three tomograms
  959×927 while their labels are 960×928, modes int8/int16/float32 mixed.
- The API's segmentation list omitted a label file that exists on FTP.
- Particle CSVs: `x,y,z` in bin-4 voxels of the deposited IMOD tomograms (13.48 Å), no orientations. All points lay
  inside the deposited tomogram bounds, which confirmed the column order. Converted to STAR with the frame stated in
  the header and kept blind.

## Transfer

Three size-balanced rsync streams plus a metadata stream on a data-transfer partition: ~1.7–2 MB/s aggregate on
that day (≈ 0.6 MB/s per connection); the whole 54 GB took 10 h 09 min (1.5 MB/s), with two stream retries.
All 1,150 files then matched their exact sizes, yet **15 were corrupt** (EBI error text inside the data): motion
correction reported unreadable frames in 14 movies. They were found by scanning for `<Error><Code>`, confirmed with a
full checksum against EBI, and replaced. The skill's verification now scans for this text.

The HTTPS mirror refused connections after ~100 quick small-file requests during exploration, and the API returned
empty responses after a short burst. FTP and rsync kept working.
