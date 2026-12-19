# EMPIAR-<ID> data inventory

<One-line description.> Started <YYYY-MM-DD>.
**Goal:** <what the user will do with the data; which targets; what counts as ground truth>.
Sources: EMPIAR API, FTP manifest (exact bytes), MRC header byte-range reads, small text files.

## 1. Entry at a glance
| Field | Value |
|---|---|
| Title / DOI | |
| Deposited / released / updated | |
| Authors / PI | |
| Citation (paper, preprint?) | |
| Size | API "<x> GB" (GiB) = <y> GB (10^9) in <n> files (manifest) |
| Content | <n tilt series / micrographs / imagesets> |
| Linked EMDB | <ids, see Section 6> |

## 2. File tree and sizes
| Folder | Content | Files | Size | Needed? |
|---|---|---:|---:|---|

### Download tiers
| Tier | What | Size | Status |
|---|---|---:|---|
| 0 | small files (< 2 MB: mdocs, xf, tlt, csv, txt, xml) | | |
| 1 | pipeline input (frames + gain + ...) | | |
| 2+ | optional (tomograms, stacks, labels) | | |

## 3. Acquisition parameters
| Parameter | Value |
|---|---|
| Microscope / camera / kV | |
| Pixel size (unbinned) | from API/mdoc, not from tomogram headers |
| Frames per tilt, format | |
| Tilt scheme / range / step | from `mdoc_summary.py` |
| Tilt axis | |
| Dose per tilt / total | |
| Defocus | |
| Sessions (dates) and gain refs | |

### Per tilt series
| Set | TS | Tilts (orig → kept) | Scheme | Dose | Defocus | Notes |
|---|---|---|---|---|---|---|

## 4. Annotations / ground truth (if any)
Format, coordinate frame (binning, tomogram dims, origin convention), completeness caveats, blinding decision.

## 5. Processing implications
Numbered list: import, gain, mdoc rewriting, tilt exclusion, CTF peculiarities (phase plate), alignment arms.

## 6. Reference maps (EMDB)
| EMDB | Content | Res. (Å) | Å/px | Box |
|---|---|---:|---:|---:|

## 7. Quirks and red flags
Numbered, each with its evidence (file, header value, count).

## 8. Decisions
| Decision | Choice |
|---|---|

## 9. Download record
Job id, node, streams, files and bytes, wall time, MB/s, verification result.

## 10. Local layout
```
<tree, depth 2-3>
```
