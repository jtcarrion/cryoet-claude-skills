---
name: pick-particles
description: Guide to choosing how to pick particles in cryo-ET tilt series, for users who are not sure which tool fits. Asks a few questions (what particle, how big, how abundant, known structure, GPU, existing coordinates or labels), recommends a route and hands over to the skill that runs it - jolt-pick-particles for a quick first particle set plus a refined alignment (2D picks on the tilt images from Topaz-Tilt weights or the DoG picker, combined in 3D by JOLT), tm-pick-particles for a known structure by template matching, or an external picker. Explains picking in 2D on tilt images, which is new to most cryo-ET users, how it differs from picking in tomograms, Topaz versus DoG, where the pretrained Topaz-Tilt weights come from, and when fine-tuning is worth it. Use this whenever the user asks which picker or tool to use, what the options are, JOLT versus template matching, Topaz versus DoG, what 2D picking on tilts is or why it works, how to get particles quickly, or says they do not know how to start picking - even if they only say "how should I find my particles?". To run a chosen picker use jolt-pick-particles or tm-pick-particles directly.
---

# Choosing how to pick particles

This skill helps the user choose a picking route and understand it. It runs nothing itself: the installers, job scripts and
checks live in **jolt-pick-particles** and **tm-pick-particles**. Once the user has chosen, load that skill and follow it.
Answer the question that was asked first, in plain words; do not recite everything below.

## Setup check

> **No shell or restricted permissions?** Read `~/.config/cryoet-skills/config.sh` (or `$CRYOET_SKILLS_CONFIG`) directly:
> `JOLT_ENABLED`, `DOGPICK_BIN` and `WARP_ENV_SCRIPT` show what is installed. Say the live check was not run, then go on.

```bash
source "${CLAUDE_SKILL_DIR}/scripts/_lib/cryoet_config.sh" || echo "no config: advice still works; run the cryoet-workflow setup before any job"
cryoet_have jolt && echo "JOLT: yes" || echo "JOLT: not installed"
[ -f "${JOLT_WEIGHTS:-}" ] && echo "Topaz-Tilt weights: yes" || echo "Topaz-Tilt weights: no"
[ -x "${DOGPICK_BIN:-}" ] && echo "DoG picker: yes" || echo "DoG picker: not installed"
cryoet_have warp && echo "WarpTools (template matching): yes" || echo "WarpTools: not configured"
```
Recommend what fits the particle, not what happens to be installed; then say what is missing and how to get it. Advice needs no
config. Never install or submit anything without a yes.

## 1. Ask (only what you do not know yet)

1. **Do you already have coordinates?** From which program, at what pixel size, in which tomogram frame?
2. **What is the particle**, how large (A), roughly how many per tomogram, isolated or crowded? Solid or hollow?
3. **Is its structure known** (an EMDB or PDB entry, or your own map)?
4. **What data is ready?** An aligned Warp project, the raw tilt stacks and their pixel size. A GPU?
5. **Do you have labels**: hand-picked or published positions for a few tilt series?

If the user wants an answer right away, state your assumptions and recommend.

## 2. Recommend

| situation | route | run it with |
|---|---|---|
| coordinates exist | check them on the tomograms, then refine | jolt-pick-particles (`check_picks.py`), relion-refine |
| abundant, ribosome-like, aligned Warp project | **JOLT with the Topaz-Tilt weights**: the quick first choice | jolt-pick-particles |
| other particle of known size, fairly isolated, no labels | **JOLT with the DoG picker** | jolt-pick-particles (`PICKER=dog`) |
| hollow particle, or size uncertain | JOLT with DoG `pyramid` | jolt-pick-particles |
| one specific complex with a known structure, especially if rare | **template matching with controls** | tm-pick-particles |
| good labels, and the released weights miss too many | fine-tune Topaz, then JOLT | jolt-pick-particles (`references/finetuning.md`) |
| very small and crowded, such as nucleosomes | warn first: every 2D picker tested was near chance. Template matching with controls on one tomogram | tm-pick-particles |
| filaments or membranes | neither route is built for these; use a dedicated tool and bring its STAR file | external |

**End every recommendation with what is installed and what is not** (Setup check), and which skill installs it: JOLT, Topaz, the
weights and the DoG picker all come from jolt-pick-particles (`install_jolt.sh`, `install_dogpick.sh`).

Give one recommendation, the reason in a sentence, the main risk, and the runner-up. Suggest 2-3 tilt series first. If two
routes are close, run both on the same series and compare them: published positions if any, otherwise the refined map.

**JOLT as the quick start.** It needs no template and no training, takes minutes per tilt series on a GPU, and gives both a
particle set and a refined tilt-series alignment. Describe that honestly: a quick *first* set to check and clean, and an
alignment to *test* against the original, not one that is known to be better. Most evidence so far is on ribosomes. JOLT is
pre-release software.

## 3. JOLT or template matching?

| | JOLT (2D picks, then 3D) | template matching |
|---|---|---|
| finds | anything the 2D picker marks consistently across tilts | what resembles your template |
| you need | an aligned tilt series; a 2D picker that can see the particle | a known structure, CTF, a tomogram |
| also gives | a refined alignment | particle orientations |
| main risk | mixed species and false picks: clean up by 3D checks and classification | template bias: everything looks a bit like the template |
| so always | check picks against shifted and mirrored positions | run null templates and a positive control |

They answer different questions: "where are my abundant particles?" and "is this complex here, and where?". Using both is
reasonable, for example JOLT for ribosomes and template matching for a rarer complex in the same cells.

## 4. Picking in 2D, explained

Most cryo-ET users pick in the tomogram. If the idea of picking on tilt images is new to the user, explain it: read
`references/picking-in-2d.md` (why it works, the steps, Topaz versus DoG, the weights, common questions).
In two sentences: each tilt image is picked on its own, generously, so many picks are wrong. JOLT then keeps only the picks
that point to the same 3D position from many tilt angles, and refines the alignment while doing so.
When Topaz comes up, also say that ready-made weights for tilt images (Topaz-Tilt, trained on ribosomes) are public on Zenodo
(10.5281/zenodo.24144234) and that jolt-pick-particles' `install_jolt.sh` downloads them, so no training is needed to start.

## 5. Hand over

Name the skill, say what it will ask, and load it once the user agrees. Pass on what you learned: particle, diameter, pixel
size, alignment, tilt series for the pilot, labels, GPU. If the project has a record, note the choice:
```bash
"$CRYOET_PYTHON" "${CLAUDE_SKILL_DIR}/scripts/_lib/project_state.py" add <PROJECT> decisions '{"what":"picking route","choice":"jolt-topaz|jolt-dog|tm|external","evidence":"<why>"}'
```

## Inputs / Outputs (handoff)

| artifact | path | produced / consumed | by |
|---|---|---|---|
| picking decision | `decisions[]` in `cryoet_project.json` | produced | this skill -> cryoet-workflow |
| particle STAR | - | not produced here | jolt-pick-particles, tm-pick-particles |

## General rules

- **No picker's output is a particle set yet.** Whatever the route: check positions on the tomogram, remove gold beads, and let
  a refined map decide.
- **The number of picks says nothing about quality.** Pickers fill their quota with noise. Compare with shifted positions.
- **Give raw counts** with any recall: found / known, and how many picks it took.
- **Do not oversell.** If no route is likely to work for this particle, say that before any compute is spent.

## References
- `references/picking-in-2d.md` - picking on tilt images for people who know tomograms; Topaz, DoG, weights, FAQ.
