# Eval baseline

`claude plugin eval . --runs 1 --ablation none --scaffold --trust-plugin --no-publish -j 4 --judge-model sonnet`
Mode: read-only tools (no Bash), generic fixture config (evals/_fixtures), no cluster data. Tests routing and the
quality of the advice/plan; execution is covered by tools/lint.py and the end-to-end test.

| date | commit | skill fired | behaviors passed | cost |
|---|---|---|---|---|
| 2026-11-21 | 652f1b2 | 33/33 | 129/150 (86%) | $10.45 |
| 2026-12-01 | bf15792 (0.1.1, chimerax-figures + m-refine only) | 10/10 | chimerax-figures 16/20; m-refine setup-from-relion 10/12 and weights-and-port 7/8 (2 runs each) | $7.84 incl. reruns |

Per skill: relion-refine 23/23, warptools-preprocess 24/27, cryoet-workflow 12/14, tomodrgn-run 17/19,
m-refine 17/21, teamtomo-preprocess 21/26, chimerax-figures 15/20. Single run per case: expect +-5% noise.
After this run: teamtomo stop rule narrowed (hand-off/status don't need TeamTomo installed).

Edit rubrics in `graders/criteria.md.src`, then `python3 tools/split_rubrics.py`. Fixture config:
`evals/_fixtures/config-generic.sh`, then `tools/make_eval_scaffolds.sh`.
| 2026-12-01 | 12405fb (0.1.1, teamtomo-preprocess only) | 5/5 | 21/26 (baseline 21/26); xml-to-tomograms-4gpu reruns 6/6, 5/6 (first run 3/6 = noise) | $2.04 |

0.1.1 notes: first 0.1.1 run scored chimerax-figures ~9/25 because 'ask before installing the CNN' made the agent stop at
the question; fixed in bf15792 (ask AND give install + fallback commands + all level-independent work). The #1.1 regression
items pass. ligand-closeup c1/c2 stay strict: with no shell the levels are conditional placeholders, which judges score as FAIL.
