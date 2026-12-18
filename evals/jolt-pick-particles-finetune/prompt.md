---
max_turns: 25
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Bash]
tags: [jolt-pick-particles]
---

I want to fine-tune Topaz on my own data. I have refined ribosome positions for 10 tilt series in `/data/me/refined.star` (tomogram pixels at 10 A/px, picked on Warp tomograms), about 300 per series. The Warp project is `/data/me/warp`, series TS_01 to TS_40, tilt stacks at 10 A/px; the labeled ones are TS_01 to TS_10.
