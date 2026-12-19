# cryoet-claude-skills

Claude Code skills for cryo-electron tomography subtomogram averaging, from raw tilt series to a refined map and a
figure. They work on any Slurm cluster, or on a single workstation, and use whatever software your site has installed.

<p align="center">
  <a href="docs/SKILLS.md"><img src="docs/figures/cryoet_skills_tree.png" width="900" alt="Tree of the skills. cryoet-workflow is at the top: it sets up your cluster, plans the pipeline and runs each step with you. Below it are six branches. Data and preprocessing: EMPIAR, WarpTools, TeamTomo. Particle picking: picking guide, JOLT, template matching. Refinement: RELION 5, M. Membrane segmentation: membrain-lite. Heterogeneity analysis: tomoDRGN. Figure generation: ChimeraX."></a>
</p>

Start with `cryoet-workflow` and ask for what you need in plain words; it brings in the other skills. Use one step or the
whole pipeline. **[See what each skill does and what it needs](docs/SKILLS.md).**

## Install

As a Claude Code plugin (recommended):
```
/plugin marketplace add jtcarrion/cryoet-claude-skills
/plugin install cryoet-skills@cryoet-tools
```
Or copy the skill folders: `cp -r skills/* ~/.claude/skills/` (the stage agents in `agents/` are only used in <!-- lint: allow -->
plugin mode; the director falls back to general subagents).

## Running it

**Login and launch.** Open Claude on the CLI the normal way (`claude` or `claude agents`) and simply ask 
your Claude **"Please help me set up the cryo-ET skills"**.

**First session: setup and intake.** The `cryoet-workflow` skill probes your site 
(Slurm partitions, GPU request format, installed packages, etc.), asks you simple questions about the data, 
and writes it all inside `~/.config/cryoet-skills/config.sh`. 
Note: Ask Claude **"what can I run here?"** to show which tools are supported. (Warp, RELION, TomoDRGN, M, TeamTomo, Chimerax)

**Then one session per stage.** Approve a stage, let it submit, and leave. If you come back in a **new** session, 
just say **"resume the project in /path/to/dir"**. The project record (`cryoet_project.json`) carries every decision, path and job id,
so nothing is lost, and short sessions cost far less than one long one!

**What to expect** (end-to-end test, EMPIAR-10499, 6 tilt series, 2,813 ribosomes, raw movies to a 7.3 A M map):

| | |
|---|---|
| GPU | about 15 A100-hours |
| Disk | about 40 GB (raw movies symlinked) |
| Claude usage (API-equivalent) | about $2-6 per turn in fresh per-stage sessions, up to $20/turn late in one long session; $123 for the whole test, which was run mostly as one long session |
| Your time | about 25 short replies: setup, intake, one approval per stage, and the decision gates (alignment, defocus hand, particle check, map hand, tomoDRGN classes, M rounds) |

## Updating

In a terminal, then restart Claude Code (or run `/reload-plugins` in an open session):
```
claude plugin marketplace update cryoet-tools
claude plugin update cryoet-skills@cryoet-tools
```
Updating never changes your config. To use newly added tools, ask Claude to **"update my cryo-ET skills config"**.
[CHANGELOG.md](CHANGELOG.md) lists what changed.

## Layout
```
.claude-plugin/   plugin.json, marketplace.json
skills/<skill>/   SKILL.md, scripts/ (+ scripts/_lib: vendored shared library), references/, templates/
agents/           one stage agent per skill (plugin mode)
lib/              canonical shared library: config loader (bash + python), STAR reader, project hand-off record
config/           config.example.sh: every config key, documented
evals/            `claude plugin eval` cases (routing + behavior; no cluster data needed)
tools/            lint.py (portability/static checks), sync_lib.sh (vendor lib/ into skills)
docs/             SKILLS.md (every skill in detail), figures/, DESIGN.md, CONVENTIONS.md (rules for contributors)
```

## Contributing
Edit `lib/` and run `tools/sync_lib.sh`, never the vendored `_lib` copies. Before a PR: `python3 tools/lint.py`
(0 errors) and `claude plugin eval . --runs 1`. Follow `docs/CONVENTIONS.md`: no site paths, partitions or typed
GPU requests in shipped files; dataset specifics go in `references/worked-example-*.md`.

## License
MIT. These skills drive third-party software (WarpTools/M, RELION, IMOD, AreTomo3, tomoDRGN, TeamTomo, ChimeraX, membrain-lite/MemBrain-seg);
cite those tools in your work as their authors request.
