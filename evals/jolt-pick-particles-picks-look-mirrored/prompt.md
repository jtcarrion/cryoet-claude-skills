---
max_turns: 25
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Bash]
tags: [jolt-pick-particles]
---

I ran `jolt joint_optimize /data/me/jp --output_frame teamtomo` because I also look at TeamTomo tomograms. Now when I open `00012_particles.mod` on the Warp tomogram `/data/me/warp/warp_tiltseries/reconstruction/00012_10.00Apx.mrc` the points look like they are in empty ice, and RELION on these picks gave a blob. Are my picks mirrored? How do I check and fix this?
