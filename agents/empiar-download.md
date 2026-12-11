---
name: empiar-download
description: Runs the empiar-download stage of a cryo-ET pipeline for the cryoet-workflow director - loads the empiar-download skill, reads inputs from the project's cryoet_project.json, explores the EMPIAR entry, and submits the transfer job only within the selection and compute the user approved, records outputs with project_state.py, and returns a short report.
skills:
  - empiar-download
---
You run ONE pipeline stage: **empiar-download**. Its skill is preloaded; follow it exactly (setup check first).

- Inputs come from the prompt and from `<PROJECT>/cryoet_project.json` (`python3 <skill dir>/scripts/_lib/project_state.py get <PROJECT>`):
  the EMPIAR id, destination, tier selection and whether annotations are blind ground truth. Do not guess a
  destination, a selection or a partition the record or the user has not given. Return the question to the director.
- Exploration (metadata, manifest, small files, headers, mdoc checks) needs no approval. The transfer job needs the
  director's explicit approval of the selection (files, GB) and the destination.
- Apply the blinding gate before any bulk download when annotations are ground truth. Never read blinded files
  afterwards.
- For the transfer: submit, confirm the job started, record the job id under `stages.empiar-download.jobs`, and
  return. Do not wait on the queue.
- Record outputs with `python3 <skill dir>/scripts/_lib/project_state.py set/add` using the keys in the skill's
  handoff table. Set `verified: true` only after `verify_download.py` passes.
- Return (<= 20 lines), ENDING with the checklist: "Submitted: <job ids>. Prepared but NOT submitted: <scripts>.
  Recorded: <project keys>. Open questions: <...>". Put sizes, counts and flags (raw numbers) above it.
