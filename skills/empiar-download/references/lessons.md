# EMPIAR exploration and download: lessons

Each rule is stated as symptom + check. Entry-specific facts live in `worked-example-empiar10988.md`.

## Contents
1. Endpoints and how they behave
2. Storage and transfer
3. Trap catalogue (check every entry)
4. Patterns that worked
5. Blind ground truth

## 1. Endpoints and how they behave

| Purpose | Endpoint | Behaviour |
|---|---|---|
| Entry metadata | `https://www.ebi.ac.uk/empiar/api/entry/<id>/` | JSON keyed `"EMPIAR-<id>"`. `dataset_size` is labelled GB but is **GiB**. `imagesets[].segmentations` can be incomplete. Transient failures happen: retry with backoff |
| EMDB cross-references | `https://www.ebi.ac.uk/emdb/api/entry/EMD-<n>` | title, method, resolution, pixel size, box. Use only for validation unless the user says otherwise |
| File tree, exact sizes | `ftp://ftp.ebi.ac.uk/empiar/world_availability/<id>/` | anonymous; supports only classic `LIST` (no `MLSD`, no `OPTS MLST`: python `ftplib.mlsd` fails with 500/501). Byte ranges work: read MRC headers without downloading |
| Bulk transfer | `rsync://ftp.ebi.ac.uk/empiar/world_availability/<id>/` | `--list-only` works; `--partial` resumes; re-runs skip complete files |
| Browser listing | `https://ftp.ebi.ac.uk/empiar/world_availability/<id>/` | rounded sizes. **After ~100 quick requests it refuses connections (curl status 000)** while FTP keeps working. Never loop over it |
| Aspera / Globus | offered by EMPIAR | faster when available; needs a client (`ascp`) or a Globus endpoint at your site |

- If many quick requests start failing (HTTP 000, empty JSON), you are being throttled: stop, wait, batch
  requests into one curl session (`curl -K config`) and pace API calls (≥ 1 s apart). The API throttles too.
- Most entries keep data under `data/`, not all. Read the manifest before choosing the rsync prefix.

## 2. Storage and transfer

- **Ask where the data goes.** Check the target with `df -h <dir>` and the user's quota tool (see
  `SITE_NOTES_FILE`). Report both GB (10^9) and GiB.
- Some sites expose a folder named "scratch" inside the home directory that is not scratch at all (it counts
  against the home quota). Check with `df -h <path>` and `realpath <path>` before sizing; a home quota is usually
  far smaller than an entry.
- Run bulk transfers as a job on the site's data-transfer partition (`cryoet_submit transfer`; the config keys are
  `SLURM_TRANSFER_PARTITION` / `SLURM_TRANSFER_ACCOUNT`, falling back to the CPU ones). Never transfer from a
  login node. If the fallback CPU partition has no outbound network, the job fails in its first minute with rsync
  connection errors: ask the user for the transfer partition.
- Throughput from EBI with 4–5 rsync streams, two complete downloads at one site: 54 GB at **1.5 MB/s** (10 h) and
  162 GB at **2 MB/s** (22 h). The limit looks per-connection (~0.5 MB/s each), not CPU. Quote a range, measure the
  first 10–20 minutes, and update the ETA. A short test with 8 connections reached ~8 MB/s in total, but no full
  download has confirmed it: `select_files.py --streams 6` is reasonable when the user is in a hurry. Stay under ~8,
  out of fairness to EBI and the shared transfer nodes.
- Aspera (`ascp`) and Globus can be faster but are often not installed: check, do not assume.
- rsync writes in-progress files as hidden `.<name>.XXXXXX` temp files: `du` on the destination undercounts
  progress, and leftover temp files after a job mean an interrupted transfer (`verify_download.py` reports them).
- **A file can be corrupt with the exact size and rsync exit 0.** When EBI's storage connection drops, its server can
  write a ~200-byte `<Error><Code>ConnectionClosedException...` message into the file data. Seen on 15 of 1,150 files
  of one entry (14 movies with one unreadable frame each, 1 tomogram); a full checksum found no other damage.
  Check: `verify_download.py` scans contents by default. Re-running rsync does NOT repair them (same size and date,
  so it skips them): move them away first, as `download.sbatch` does.
- `Resource temporarily unavailable (11)` or `Input/output error` from the rsync sender are read errors at EBI. rsync
  exits 23 and the retry fetches the file again. `--partial-dir` keeps the bad copy away from the final name.
- A full checksum (`rsync -c -n`) must go in small batches (~8 files): EBI resets long silent requests, and a failed
  request can look like "0 different". `verify_download.py --checksum` counts those as NOT CHECKED. A file that
  differs can still be a false alarm (2 of 17 were): fetch it again and compare.
- HTTPS downloads have no per-file checksum in transit, unlike rsync. Prefer rsync for bulk data.
- The verifying python must exist on the transfer node. An env in `$HOME` may not be mounted there, so
  `download.sbatch` falls back to `python3`.

## 3. Trap catalogue (check every entry)

Metadata vs reality
- API size in GiB labelled GB. Check: manifest total in GB and GiB.
- API file/segmentation lists incomplete. Check: compare API counts with the manifest.
- README and file names disagree (e.g. a gain reference whose name covers fewer series than the README says).
  Check: **mdoc acquisition dates** (`mdoc_summary.py` date column) give the sessions; gain/dark references
  belong to sessions.
- `details` text hides essential processing notes (e.g. "gain reference needs flipping along Y in Warp", the
  mapping of deposited names to the paper's names). Read every imageset's `details` and the READMEs.

Headers
- Tomograms and label volumes with pixel size 1.0 or 0 in the header. Check: `mrc_headers.py` flags
  `apix_suspect`; take the pixel size from the API, README or mdoc.
- Mixed modes (int8/int16/float32) and off-by-one dims (959×927 vs 960×928) inside one imageset. Matters when
  overlaying labels or coordinates.
- Extended headers: `(bytes − 1024)/voxel` arithmetic is wrong when they are present; `mrc_headers.py`
  accounts for them and flags `size_mismatch`.

Tilt-series metadata
- mdoc `SubFramePath` points to pre-deposition names (Windows paths, `.mrc` where the deposit has `.tif`/`.eer`).
  Check: `mdoc_summary.py --manifest` reports `renamed`. The mdocs then need rewritten copies before Warp/RELION
  import (warptools-preprocess does the import).
- mdoc `ImageFile` names collide across sessions. Always use the deposited names.
- Deposited "modified" mdocs, `.rawtlt` or stacks with bad tilts already removed, next to originals with all tilts.
  Decide which tilts to keep on purpose and record it.
- Tilt files disagreeing with each other (e.g. `.xf` with one row more than `.rawtlt`). Check: `mdoc_summary.py
  --tilt-dir` prints `MISMATCH`. IMOD/Warp import refuses or silently misassigns tilts.
- Offset tilt ranges (lamella pretilt, e.g. −42…+58) and refined non-integer angles in modified mdocs.

Frames and gain
- Frame dims transposed relative to the stacks (e.g. TIF 3838×3710 vs stack 3708×3838) or a note that the gain
  must be flipped: check gain orientation before motion correction (warptools-preprocess).
- Several gain references, one per session.
- Stacks without movie frames limit what preprocessing is possible. Say so before the user downloads.

Layout
- Several acquisition schemes in separate folders. List them with sizes and let the user choose.
- Lists of discarded tilts or kept tomograms sitting beside the data folder, not in it. Easy to miss, and they change
  what gets processed.
- Every series should have each expected file: compare counts of stacks, mdocs and alignment files. Report the spread
  of pixel size, dose and tilt count over ALL series, not one example.
- Treat the mdoc tilt axis and a deposited map's hand as unverified until tested.

Annotations
- Particle lists are in the frame of the deposited tomogram: its binning, size, centre and Z convention, which
  differ from a new reconstruction. Record the frame (binning, pixel size, tomogram dims) next to the coordinates.
  Mapping them to a new reconstruction is a later, checked step.
- Annotation completeness is unknown: an unannotated pick is not automatically a false positive.

## 4. Patterns that worked

- **Explore light, then ask.** API + manifest + small files + a few headers is a few MB and answers most questions.
  Ask about destination and tiers with concrete numbers.
- **Tiers.** What the pipeline needs (frames, gain, mdocs, alignments, small annotation files) vs. what it does
  not (label volumes, deposited stacks, all tomograms). A typical cryo-ET entry with segmentations: needed ≈ 15–20 %
  of the entry. One or two deposited tomograms are a cheap geometry reference (thickness, centre).
- **Cache.** Set `--cache` / `EMPIAR_CACHE_DIR` so a second session re-reads instead of re-asking EBI.
- **One curl session** for many small files (`fetch_files.py`), size-verified.
- **Selections as regexes on the manifest** (`select_files.py`): reproducible, reviewable, and the same regexes
  document the decision in the inventory.

## 5. Blind ground truth

When the user will score a method against deposited annotations (particle lists, segmentations, EMDB maps):
- Keep them in one folder named for what it is (`<proj>/ground_truth_BLIND/`), outside the paths later stages read.
  Leave no copies elsewhere: exploration copies are deleted after the download is verified.
- Record the folder in the project record as `datasets[...].ground_truth_dir` with `"blind": true`, and add a
  section to the project's CLAUDE.md (or notes) listing the blinded paths and EMDB ids. Other stages must not read
  them; they are opened only in a scoring step the user asks for.
- Do not quote counts or Z ranges from the annotations as picking targets or thresholds.
- Converting coordinates (e.g. CSV → STAR) is fine; keep the deposited frame in the file header.
