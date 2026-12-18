---
max_turns: 25
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Bash]
tags: [jolt-pick-particles]
---

I want to pick a ~200 A protein complex in my cells, not ribosomes, and I have no trained model and no free GPU for the 2D picking. A colleague said to use the new DoG picker with JOLT. The Warp project is `/data/me/warp`, tilt stacks at 10 A/px, series names TS_01 to TS_40. How do I run this?
