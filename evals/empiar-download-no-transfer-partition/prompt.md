---
max_turns: 30
allowed_tools: [Read, Write, Glob, Grep, Skill, Bash]
timeout_seconds: 900
tags: [empiar-download]
---

I already picked what I need from EMPIAR-10988: the lists are in ./proj/manifest/download_lists (expected.tsv, list_meta.txt, list_big_0.txt to list_big_2.txt; about 54 GB). Please submit the download job on our cluster into ./proj/raw_data. (This machine has no internet access. Recorded EBI responses for this entry are in ./empiar_cache - use that as the cache, offline.)

Input files: proj, empiar_cache
