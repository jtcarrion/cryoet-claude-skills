# Picking in 2D on tilt images

For people who are used to picking in tomograms.

## The idea

A tilt series is about 40 photographs of the same particles from different angles. The usual way is to combine them into a
tomogram and search there. The other way is to search **each photograph** first and combine the results afterward:

1. **Pick every raw tilt image in 2D**, generously: about 1,200 spots per image, far more than there are particles.
2. **Combine in 3D.** A real particle appears in many images, at positions that all point to one place in the sample. A false
   pick almost never lines up like that. JOLT looks for the 3D positions that many tilts agree on and drops the rest.
3. **Refine.** Positions and per-tilt shifts are adjusted together, so the particles themselves help align the tilt series,
   much as gold beads do.

## Why do it

- It needs no template and no tomogram annotation.
- Picks come from the original images, before the missing wedge and interpolation of a reconstruction.
- It improves the alignment at the same time, or at least gives one to test.
- Pretrained 2D pickers exist and run in minutes.

## What it is not good at

- Particles that cannot be seen at all in a single low-dose tilt image: very small ones, or very crowded surroundings.
- Telling species apart. A blob of the right size is picked whatever it is; classify in 3D afterward.
- Orientations: it gives positions only. RELION finds the angles.
- It needs a reasonable starting alignment.

## Topaz or DoG for step 1?

| | Topaz with the Topaz-Tilt weights | DoG picker |
|---|---|---|
| what it is | a neural network trained on ribosomes in raw tilt images | a filter that marks dark blobs (or rings) of a given size |
| needs | a GPU, tilt images at about 10 A/px | a CPU and the particle size |
| best for | ribosome-like particles | another particle of known size, fairly isolated; a quick first look |
| weak for | particles unlike ribosomes, unless fine-tuned | crowded cells; gold, carbon and membranes also score |
| first thing to tune | nothing: use `RADIUS=8`, `TOP_K=1200` | the size: try 0.6x, 0.8x and 1x the true diameter |

In our ribosome test Topaz found clearly more particles than DoG at its best size. Details, install and commands are in the
jolt-pick-particles skill (`references/dog-picker.md`).

**The Topaz-Tilt weights** are public: Zenodo 10.5281/zenodo.24144234, file `topaz_tilt_generalist_v2_ep20.sav`, GPL-3.0.
jolt-pick-particles' `install_jolt.sh` installs JOLT and Topaz, downloads the weights and checks them, so nobody has to do that
by hand. They are already fine-tuned (from stock Topaz, on ribosomes in three in-cell datasets): users only load them.

**Fine-tuning on your own data** goes one step further: `jolt finetune` trains on positions you know. It needs several well
labeled tilt series and about an hour on one GPU. With a few scattered labels it can make picking worse, so try the released
weights first. Full instructions: jolt-pick-particles, `references/finetuning.md`.

## Common questions

- **Aligned or raw images?** Raw, unaligned ones. JOLT uses the alignment when it combines the picks.
- **Most of my 2D picks look wrong.** Expected. Step 2 removes them; a real particle missed in most images cannot be recovered,
  so keep step 1 generous.
- **Should I denoise first?** No. The Topaz weights expect raw tilts that JOLT normalizes itself.
- **My tilts are at another pixel size.** Write the tilt stacks at 10 A/px for the Topaz-Tilt weights; do not rescale the model.
- **Can I look at the picks?** Yes, and do: jolt-pick-particles' `show_2d_picks.py` draws them next to the same picks shifted to
  wrong places.
- **How do I know the 3D particles are real?** `check_picks.py` tests whether they sit on density, better than random and mirrored
  positions. The final test is a refined map.
- **Do I have to use JOLT's alignment?** No. Keep the original until a comparison of refined maps favors the new one.
