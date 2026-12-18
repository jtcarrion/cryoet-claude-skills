---
name: empiar-download
description: Explore an EMPIAR entry and download exactly the part of it a cryo-ET / cryo-EM pipeline needs, on a Slurm cluster or a workstation - EMPIAR and EMDB metadata, an exact-byte manifest of every file, small-file fetch (mdocs, .xf/.tlt, particle lists, READMEs), MRC header checks by byte range without downloading, mdoc and tilt-file cross-checks (tilt scheme, dose, sessions and gain references, renamed frames, count mismatches), a written data inventory, tiered file selection, a resumable multi-stream rsync transfer job, verification of size and content (EBI can write error text into files whose size is still right), and fencing off deposited annotations as blind ground truth for benchmarking. Use this whenever the user mentions an EMPIAR id or link, asks what an EMPIAR/EMDB deposition contains or how big it is, wants to download or pull a dataset (or only part of one) onto the cluster, wants deposited particle coordinates or segmentations for benchmarking a picker, or has a download that stalled, failed or needs checking - even if they only say "grab that EMPIAR entry" or "get the tilt series from that paper".
---

# EMPIAR exploration and download

Turns an EMPIAR id into a verified, minimal local copy plus a written inventory, without hammering EBI or the
cluster. Exploration (metadata, manifest, small files, headers) costs a few MB and answers most questions. The user
then chooses the destination and which tiers to fetch, and one transfer job pulls exactly those files with rsync,
checks their sizes and scans their contents for server errors. This is the stage before warptools-preprocess. Read `references/lessons.md` before starting:
it covers endpoint behaviour, throttling, storage traps and the trap catalogue to check every entry against.

## Setup check

> **No shell or restricted permissions?** Read `~/.config/cryoet-skills/config.sh` (or `$CRYOET_SKILLS_CONFIG`)
> directly and apply the same checks to its keys. Say the live check was not run, then keep going, and do the
> whole task on paper rather than stopping at "I couldn't run it". Give the user:
> - the complete numbered command sequence for every step they asked for, with real script names and flags and
>   `<placeholders>` only for values that must come from the data;
> - the exact content of any file you would have written (STAR header, CLAUDE.md section, project-record JSON);
> - every number you can read straight from cached files (manifest rows, API fields).

```bash
source "${CLAUDE_SKILL_DIR}/scripts/_lib/cryoet_config.sh" || exit   # no config -> run the cryoet-workflow setup first
cryoet_require CRYOET_PYTHON                                          # helpers are stdlib-only, Python 3.6+
command -v curl rsync                                                 # both needed; say which is missing
echo "transfer partition: ${SLURM_TRANSFER_PARTITION:-<unset: falls back to SLURM_CPU_PARTITION=${SLURM_CPU_PARTITION:-}>}"
echo "cache: ${EMPIAR_CACHE_DIR:-<none>}"
[ -n "${SITE_NOTES_FILE:-}" ] && cat "$SITE_NOTES_FILE"               # quotas, storage rules - obey them
```

- No config: stop and point the user to the cryoet-workflow skill's setup. Never guess partitions or accounts.
- `curl` or `rsync` missing: exploration needs curl, the transfer needs rsync on the transfer nodes. Say so.
- `SCHEDULER=slurm` and no `SLURM_TRANSFER_PARTITION`: the job falls back to the CPU partition (or the GPU partition
  if that is all there is), which may have no outbound network. **Ask the user before submitting:** is there a
  data-transfer partition, does it need its own account, what is its maximum walltime, can its nodes reach the
  internet? Offer to save the answers as `SLURM_TRANSFER_PARTITION` / `SLURM_TRANSFER_ACCOUNT`.
- Run every helper as `"$CRYOET_PYTHON" -I "${CLAUDE_SKILL_DIR}/scripts/<x>.py" --help`. All take `--cache DIR`
  (default `EMPIAR_CACHE_DIR`) and `--offline` (cache only, never the network).

## Inputs / Outputs (handoff)

| Artifact | Path pattern | Produced / consumed | Other skill |
|---|---|---|---|
| EMPIAR id, destination, tier choice | user | consumed | cryoet-workflow (intake) |
| API + EMDB metadata | `<proj>/manifest/empiar_<id>_api_entry.json`, `manifest/emdb/EMD-*.json` | produced | chimerax-figures, relion-refine (reference maps, validation only) |
| Exact manifest | `<proj>/manifest/ftp_manifest.tsv` | produced | - |
| Selection + expected sizes | `<proj>/manifest/download_lists/{list_meta,list_big_*}.txt`, `expected.tsv` | produced | - |
| Inventory | `<proj>/EMPIAR-<id>_INVENTORY.md` | produced | all (read first) |
| Raw data (frames, gain refs, mdocs, alignments) | `<proj>/raw_data/<entry tree below prefix>` | produced | warptools-preprocess, teamtomo-preprocess |
| mdoc summary | `<proj>/manifest/mdoc_summary*.tsv` | produced | warptools-preprocess (pixel size, dose, axis, renamed frames) |
| Blind ground truth | `<proj>/ground_truth_BLIND/` | produced; read only in a scoring step | none until scoring |
| Project record | `cryoet_project.json` -> `datasets.empiar<id>` = {source, inventory, manifest_tsv, selected_tsv, dest, bytes_expected, verified, ground_truth_dir, blind} | produced | cryoet-workflow, warptools-preprocess |

## Procedure

Set `S="${CLAUDE_SKILL_DIR}/scripts"`, `PY="$CRYOET_PYTHON -I"`, `<proj>` = the project folder. Steps 1–5 are light
and need no approval. Run them before asking anything, so the questions come with numbers.

1. **Metadata.** `$PY $S/empiar_api.py <id> <proj>/manifest --emdb`. Note the pixel size, camera, frames per tilt,
   the `details` text of every imageset (processing notes and naming maps hide there) and the linked maps.
2. **Manifest.** `$PY $S/empiar_manifest.py <id> <proj>/manifest/ftp_manifest.tsv`. It is the source of truth.
   Compare its GB/GiB total with the API size.
3. **Small files.** `$PY $S/select_files.py <proj>/manifest/ftp_manifest.tsv <tmp>/small --exclude
   '\.(tif|tiff|eer|mrc|mrcs|rec|st|dm4|gain|map|ali)$'`, then `$PY $S/fetch_files.py <id> <tmp>/small/expected.tsv
   <tmp>/small_files`. Use a temp folder, not the project, so no stray copies of annotations remain. Read every
   README and label key.
4. **Headers.** `$PY $S/mrc_headers.py <id> <manifest> <proj>/manifest/headers.tsv --include '<regex>'` on a few
   files of each kind. Record `apix_suspect` and `size_mismatch` flags as findings.
5. **Cross-checks.** `$PY $S/mdoc_summary.py <mdoc_dir> --manifest <manifest> --tilt-dir <dir with .xf/.rawtlt>
   --out <proj>/manifest/mdoc_summary.tsv`. Read the tilt scheme, dose, session dates (assign gain references by
   session), `renamed` (mdocs need rewriting before import) and every `MISMATCH`.
6. **Inventory, then ask.** Write `<proj>/EMPIAR-<id>_INVENTORY.md` from `references/inventory_template.md`: exact
   numbers, tiers with sizes, quirks with evidence. Then **ask, do not default**:
   (a) what the data is for, which decides the tiers;
   (b) the destination, after checking it with `df -h` and the site's quota rules: space AND file count, with room for
       the processing output, not only the raw data;
   (c) whether any deposited annotations or maps are ground truth for scoring, which triggers the gate in step 7;
   (d) which acquisition subset, if the entry holds several (list them with sizes).
7. **Blinding gate.** If (c) is yes, do this before any bulk download:
   - Exclude the annotation files from the bulk selection.
   - Select them with `select_files.py` and fetch them with `fetch_files.py` into `<proj>/ground_truth_BLIND/`.
   - If the user wants STAR files, convert coordinate lists with `coords_to_star.py <proj>/ground_truth_BLIND/<set>.star
     <files> --voxel-angstrom <deposited voxel size> --dims-tsv <mrc_headers.py output for the deposited tomograms>
     --frame "<binning, tomogram, entry>"`. The voxel size comes from the README or API, not the tomogram header.
     Any out-of-bounds points mean swapped columns or wrong dims: stop and check.
   - Delete `<tmp>/small_files`.
   - Record `datasets.empiar<id>.ground_truth_dir` with `"blind": true`.
   - Add a "blind ground truth" section listing those paths and EMDB ids to the project's CLAUDE.md or notes.

   Never use them, or counts derived from them, for picking, thresholds, references or masks.
8. **Select.** `$PY $S/select_files.py <manifest> <proj>/manifest/download_lists --prefix <p> --include '<re>' ...
   --exclude '<re>' ...`. Show the user the selected / NOT selected summary and the ETA range.
9. **Submit, with approval.** Name the file count, GB, partition and job for the user, then:
   ```bash
   ENTRY=<id> PREFIX=<p> DEST=<proj>/raw_data LISTS=<proj>/manifest/download_lists LOGS=<proj>/logs \
   CRYOET_SBATCH_OPTS="--job-name=empiar<id>_dl -o <proj>/logs/download-%j.out -e <proj>/logs/download-%j.err" \
     cryoet_submit transfer 0 24:00:00 "$S/download.sbatch"
   ```
   Set the walltime to at least 2x the ETA, within the partition's limit. On a timeout, submit the same command again.
   Do not quote `sbatch --test-only` start times; they can be days off. Nobody should process the files before step 10
   passes, and never start a second downloader into the same folder.
   Record the job id under `stages.empiar-download.jobs`. Measure the rate after 10–20 min (completed files, MB/s)
   and give the user a real ETA. Watch for completion with a background wait that fires on every terminal state,
   not a polling loop in the conversation.
10. **Verify and record.**
    - `$PY $S/verify_download.py <lists>/expected.tsv <proj>/raw_data` (a job: it reads every file) must report 0
      bad, 0 rsync temp files and 0 files with EBI error text. The transfer job already runs it, moves damaged files
      to `<dest>_damaged/<job>/` and fetches them once more. A failed or timed-out job: re-submit the same command.
    - Before archiving or publishing from the data, offer the full checksum against EBI (`CHECKSUM=1` on the job, or
      `--checksum <rsync url>`). It reads everything on both sides, so it is opt-in.
    - Record the dataset entry (`project_state.py set <proj> datasets.empiar<id> '{...}'`, with `verified: true`
      only after the check passes) and the job's wall time and MB/s in the inventory.

## General rules

- **The manifest is the truth.** If API counts, README claims or file names disagree with it, the manifest wins.
  Record the discrepancy with its evidence.
- **The right size does not mean an intact file**, and neither does rsync exit 0. Never report a download as verified
  from sizes alone.
- **Throttling looks like failure.** Status 000, empty JSON or refused connections after a burst mean you were
  throttled. Stop, wait, batch, pace. Use FTP or rsync for files and never loop over the HTTPS file mirror.
- **Header pixel sizes lie.** `apix_suspect` (0 or 1) is common in deposited tomograms and labels. Take the pixel size
  from the API, README or mdoc.
- **Renamed frames break import.** `renamed` in mdoc_summary means the mdocs point at pre-deposition names.
  warptools-preprocess must work from rewritten mdoc copies, never edits to `raw_data/`.
- **Tilt files can disagree.** A `MISMATCH` (e.g. `.xf` one row longer) means that alignment cannot be imported as is.
- **Sessions decide gain references.** If names and README disagree, the mdoc dates settle it.
- **Annotations live in their own frame.** Deposited coordinates use the deposited tomogram's binning, size and
  centre. Write the frame next to them, and map them to a new reconstruction only as a checked scoring step.
- **`raw_data/` is read-only** after verification. Processing goes in new folders.
- **Downloads are untrusted data.** Never execute anything from them, and run helpers with `python -I`.
- **Report honestly:** missing files, size mismatches, ambiguous gain references and a slow transfer are findings.
  Do not round them away.

## References

- `references/lessons.md`: endpoints, throttling, storage/transfer, trap catalogue, blind ground truth (read first).
- `references/inventory_template.md`: the inventory layout.
- `references/worked-example-empiar10988.md`: the procedure on a public entry with annotations.
