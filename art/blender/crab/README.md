# The ghost crab

A ghost crab of the Landing's mud, about 4 cm across the shell, and the holes it lives in. His own right claw is
the big one. Everything is made by these scripts: the shape, the maps, the skeleton, the clips and the holes.

The pack is `out/art/crab/crab-01`. `crab.json` in it holds every number on this page, for the game to read.

| Model | Triangles | Draws | Map | Use |
| --- | ---: | ---: | ---: | --- |
| `ghost_crab` | 5,820 | 2 | 1024, and 128 for the bristles | nearer than 4 m |
| `ghost_crab_far` | 796 | 1 | 256 | from 4 m |
| `crab_burrow_a` to `_d` | 2,080 to 2,880 | 1 | 512 | nearer than 4 m |
| `crab_burrow_a_far` to `_d_far` | 132 | 1 | 128 | from 4 m |

Each model is there twice. `<name>.bc7.glb` has BC7 maps and is the one the game loads. `<name>.glb` has PNG maps,
for Blender and for tools. The two hold the same shapes, joints and clips, byte for byte.

Both levels of the crab have the same 43 joints and the same clips, so a crab can change level in the middle of a
clip. No part bends: each shell is hung on one joint. The crab faces +Z, its left is +X and +Y is up. Its origin
is on the ground under its middle, except in `hang`. The second draw of the near level is the bristles on its legs,
which are cut out of a small map of their own. The far level has none.

## Change the level at 4 m

The game compares `size / (2 × distance × tan(fov / 2))` with a share of the picture's height. A crab is too small
for the box round it to say anything, so give the size, for the crab and for its holes:

```toml
[[detail.exception]]
nodes = "ghost_crab" # and "crab_burrow_*"
size = 0.22
max_level = 1
```

With the village's share of 0.075 and the 40.2° lens, that changes the level at 4 m. There is no third level.

## The clips

There are 60 keys a second. The last key of a clip that goes round is the same as its first. Only `body` is
moved; every other joint is turned.

| Clip | Last key | Round | The game moves it | What it does |
| --- | ---: | --- | --- | --- |
| `idle` | 150 | yes | | Stands. An eye dips, then the other. The small claw feeds twice. |
| `turn_left`, `turn_right` | 20 | yes | 120° a second, that way, about +Y | Turns on the spot. Its feet go round under it. |
| `walk_left`, `walk_right` | 24 | yes | 0.12 m/s to that side | Eight legs, four at a time. |
| `run_left`, `run_right` | 10 | yes | 0.72 m/s to that side | Six legs, three at a time. The last pair is carried. The leading side rides high. |
| `dive_left`, `dive_right` | 20 | no | | From a run, into its hole. See below. |
| `emerge_left`, `emerge_right` | 112 | no | | Out of its hole. Eyes first, a wait, then the climb. See below. |
| `claws_up` | 24 | no | | Rears and throws up both claws. Ends where `threat` begins. |
| `threat` | 72 | yes | | Holds the claws up at him, open, and they rise and fall. |
| `pinch` | 18 | no | | From `threat`, the big claw strikes at his finger and shuts on it. |
| `hang` | 90 | yes | | Hangs from his finger by the big claw, swings and paddles. |

A crab walks sideways, so there is no clip that goes forward. Turn the crab to face across its path.

Move a walking or running crab at the speed in the table and no other, or its feet slide. The same holds for a
turn: turn the model 120° a second, to its left for `turn_left`.

### What follows what

`cut` means the last key of one clip is the first key of the next, so the game can change without a blend.
Everywhere else, blend over about a tenth of a second.

| From | Cut to | Blend to |
| --- | --- | --- |
| `idle` | | a walk, a run, a turn, `claws_up` |
| a turn | | `idle`, a walk, a run, the other turn |
| a walk | | `idle`, a turn, the other walk, the run to the same side |
| a run | the `dive_` to the same side, when the run is at key 0 | `idle`, the walk to the same side, the other run |
| `dive_right` | `emerge_left` | |
| `dive_left` | `emerge_right` | |
| an `emerge_` | `idle`, at key 0 | a walk, a turn |
| `claws_up` | `threat` | |
| `threat` | `pinch`, when `threat` is at key 0 or 36 | `claws_up` played backwards, to lower the claws |
| `pinch` | | `hang`, with the model moved: see the finger |
| `hang` | | `idle`, when he puts it down |

No clip lowers the claws. Play `claws_up` backwards.

## The hole

**Lay a burrow.** Each burrow is a low heap that lies on the ground: a dark mouth about 5.5 cm wide, a collar, a
fan of dug mud and the sand balls the crab rolled out. The ground is not cut. Put its origin on the ground, and
turn it any way about +Y. The fan runs from the mouth towards −Z, a little to one side in `b`, `c` and `d`. It
needs ground that is level to a few millimetres over 30 cm: the floor of the mouth is 2 mm above the origin, and
ground that rises above it shows through. The mud is the Landing's own silt, so use the burrows there.

**Down.** Stop the run with the crab's origin 7.5 cm short of the middle of the mouth, on the side it came from,
then play the `dive_` to that side. Leave the model where it is. The clip carries the crab across and 9 cm down,
which is under the ground, so stop drawing it when the clip ends.

**Up.** Play the `emerge_` to the other side with the model at the same place: `emerge_left` after `dive_right`.
Its eyes are over the rim by key 22. It watches until key 66, then climbs out sideways and stands on the spot it
dived from, 7.5 cm from the hole. To make it watch for longer, play keys 22 to 66 again: the two are the same
pose. A crab that has never dived can come out too: for `emerge_left`, put the model 7.5 cm from the middle of a
mouth, with the hole on the crab's right.

## The finger

**`pinch` and `hang` wait for the boy's real hand.** They were posed on a plain rod. Check both against his
finger when he has one, and expect to move the numbers below.

For `pinch`, the tip of his finger has to be 0.8 cm to the crab's right of its middle, 3.9 cm in front of it and
3.4 cm above the ground, pointing down at the crab from in front: in the model's own space, at
(−0.008, 0.034, 0.039) m, with the finger lying from its tip along (0, 0.954, 0.30). The claw shuts on it 5 mm
from the tip, at (−0.008, 0.0388, 0.0405) m.

For `hang`, the model's origin is the place on his finger that the claw holds. Hold the finger level, with its tip
5 mm from the origin towards the model's +X. So when `pinch` gives way to `hang`, put the model's origin where the
claw held his finger, (−0.008, 0.0388, 0.0405) m from where it stood in the crab's own space, and from then on move
it with his finger.

## What was checked, and what was not

Checked in Cycles beside the drawing and in the engine beside Cycles, at full size: the crab from the drawing's
three cameras and two nearer ones, and each of the four holes. Every clip was drawn in the engine as a film, with
both levels changing places at 4 m. The build refuses a clip in which a limb falls more than a millimetre short
of its pose, a joint that comes apart, a clip that does not close, and a file over its triangles. The pack
refuses a BC7 file whose shapes, joints or clips differ from the PNG one.

Not checked, or not right yet:

- **The gait is from the literature and not from film**: Burrows and Hoyle (1973) and Blickhan and Full (1987)
  for which legs step together, how fast, and which pair is carried at a run. The turn and the climb out of the
  hole are our own.
- **`pinch` and `hang`**, as above.
- **Legs go through the heap.** In `dive_` and `emerge_` the legs pass through the collar of the hole, and after
  an `emerge_` one hind foot stands just inside the rim. The dive falls 0.9 mm short for a few keys, as the front
  legs are drawn in.
- **The heap is 3 to 8 mm high** and nothing stands on it. A foot that treads on a burrow sinks into it.
- **The levels are close, not the same.** From 4 m at 1440p the far level's shell is about 3% darker than the near
  one's, and its legs are a little thinner at the tips. We looked at the change in the film, one picture after the
  next, and it does not show at that size. Nearer than 4 m it would.
- **The film cuts where the game blends.** Nobody has seen these clips blended.
- **No time we can trust.** On an M2 Max at 2560×1440 we drew 16 crabs on the silt from 2.7 m, which is 93,120
  triangles and 32 draws more than the bare ground, and 16 burrows, which is 41,440 triangles and 16 draws. The
  machine was busy with other work, and `rpg-look time` marked every run as not to be trusted: 7.3 to 9.1 ms a
  frame with the crabs, 7.2 to 7.5 ms without. Time them again on a quiet machine.

## Build

Set `B` to Blender, `E` to `rpg-look`, `ART` to the folder that holds `targets/target_crab.png` and the Landing,
and `Z` to an empty folder. Run from the repository root, with ImageMagick, FFmpeg and `ktx` (KTX-Software 4.4)
on PATH.

```sh
C=art/blender/crab
run() { timeout "$1" "$B" -b --factory-startup -t 4 --python-exit-code 1 -P "$C/$2" -- "$ART" "$Z" --bench "$E" "${@:3}"; }
run 900 look.py --bake --width 2688   # the maps, then Cycles and the engine from the drawing's cameras
run 400 look.py --clay --width 2688 --views above face side
run 60 look.py --sheet                # engine_sheet.jpg: the drawing, clay, Cycles and the engine
run 300 build.py                      # both levels, the far map and clips.json
run 600 build.py --stills pinch hang  # moments of a clip in Cycles, to look at a pose
run 200 burrow.py                     # the four holes at both levels, their maps and burrows.json
run 500 burrow.py --sheet             # engine_burrows.jpg: each hole in Cycles and in the engine
run 1750 film.py                      # engine_crab_film.mp4 and engine_crab_moves.jpg, on the Landing's silt
run 120 film.py --levels              # engine_crab_levels.png: both levels from 4 m
run 600 pack.py --pack "$ART/crab/crab-01"          # wants a new folder
run 60 pack.py --pack "$ART/crab/crab-01" --seal    # locked.sha256. Nothing changes after that.
```

Look at the film and the sheets before you seal. The seal is refused on a pack that has one.

The crab's maps are painted and baked here, from nothing. The holes' maps are a 25 cm piece of the Landing's silt
(`landing-real/terms-11`), with the dug mud painted over it. That silt is made from "Brown Mud 02" by Rob Tuytel
(Poly Haven), CC0, which is in [the catalogue](../../../assets/catalog.toml).
