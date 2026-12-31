# The ghost crab

A ghost crab of the Landing's mud, about 4 cm across the shell. His own right claw is the big one. It is made by
these scripts and nothing else: the shape, the maps, the skeleton and the clips.

| File | Triangles | Draws | Use |
| --- | ---: | ---: | --- |
| `ghost_crab.glb` | 5,820 | 2 | nearer than 4 m |
| `ghost_crab_far.glb` | 684 | 1 | from 4 m |

Both have the same 43 joints and the same clips, so a crab can change level in the middle of a clip. No part
bends: each shell is hung on one joint. The crab faces +Z, its left is +X and +Y is up. Its origin is on the
ground under its middle, except in `hang`.

## The clips

There are 60 keys a second. The last key of a clip that goes round is the same as its first. Only `body` is
moved; every other joint is turned.

| Clip | Last key | Round | The game moves it | What it does |
| --- | ---: | --- | --- | --- |
| `idle` | 150 | yes | | Stands. An eye dips, then the other. The small claw feeds twice. |
| `walk_left`, `walk_right` | 24 | yes | 0.12 m/s to that side | Eight legs, four at a time. |
| `run_left`, `run_right` | 10 | yes | 0.72 m/s to that side | Six legs, three at a time. The last pair is carried. The leading side rides high. |
| `dive_left`, `dive_right` | 20 | no | | From a run, into its hole. See below. |
| `claws_up` | 24 | no | | Rears and throws up both claws. Ends where `threat` begins. |
| `threat` | 72 | yes | | Holds the claws up at him, open, and they rise and fall. |
| `pinch` | 18 | no | | From `threat`, the big claw strikes at his finger and shuts on it. |
| `hang` | 90 | yes | | Hangs from his finger by the big claw, swings and paddles. |

A crab walks sideways, so there is no clip that goes forward. Turn the crab to face across its path.

Move a walking or running crab at the speed in the table and no other, or its feet slide.

**The hole.** Stop the run with the crab's origin 7.5 cm short of the middle of the hole, on the side it came
from, then play `dive_`. The model stays where it is and the clip carries the crab across and 9 cm down. The
mouth of the hole has to be about 5.5 cm wide, and the game has to make it: there is no hole in these files.

**The finger.** For `pinch`, the tip of his finger has to be 0.8 cm to the crab's right of its middle, 3.9 cm in
front of it and 3.4 cm above the ground, pointing down at the crab from in front. The claw shuts on it 5 mm from
the tip. For `hang`, put the crab's origin at that same place on his finger, with the finger level and its tip towards
the model's +X. `motion.finger` gives both.

## What was checked, and what was not

The gait is from the literature and not from film: Burrows and Hoyle (1973) and Blickhan and Full (1987) for
which legs step together, how fast, and which pair is carried at a run. The build refuses a clip in which
a limb falls more than a millimetre short of its pose, a joint that comes apart, a clip that does not close, and a
file over its triangles. The dive falls 0.9 mm short for a few keys, as the front legs are drawn in.

Not done yet: textures for the GPU (the files hold PNG maps, 1024 pixels square), a smaller map for the far level,
and the pack with its guide and seal.

## Build

Set `B` to Blender, `E` to `rpg-look`, `ART` to the folder that holds `targets/target_crab.png` and the Landing,
and `Z` to an empty folder. Run from the repository root, with ImageMagick and FFmpeg on PATH.

```sh
C=art/blender/crab
run() { timeout "$1" "$B" -b --factory-startup -t 4 --python-exit-code 1 -P "$C/$2" -- "$ART" "$Z" --bench "$E" "${@:3}"; }
run 900 look.py --bake --width 2688   # the maps, then Cycles and the engine from the drawing's cameras
run 400 look.py --clay --width 2688 --views above face side
run 60 look.py --sheet                # engine_sheet.jpg: the drawing, clay, Cycles and the engine
run 200 build.py                      # ghost_crab.glb, ghost_crab_far.glb and clips.json
run 600 build.py --stills pinch hang  # moments of a clip in Cycles, to look at a pose
run 1750 film.py                      # engine_crab_film.mp4 and engine_crab_moves.jpg, on the Landing's silt
run 120 film.py --levels              # engine_crab_levels.png: both levels from 4 m
```
