# Movement

How we turn a recording of a real person into a clip that everyone shares. The choice of sources and the reasons are in [research/motion.md](research/motion.md). The code is in [art/motion](../art/motion). It needs Python with numpy and scipy, and Blender only to draw the films.

## Build

```sh
python art/motion/fetch.py                    # the pinned captures, into out/motion/raw
python art/motion/build.py child              # out/motion/child.glb, with a report beside it
blender -b -t 3 --factory-startup -P art/motion/film.py -- \
  out/motion/child_dressed.glb out/motion/films walk
```

[sources.toml](../art/motion/sources.toml) pins every file by address and SHA-256. [clips.toml](../art/motion/clips.toml) says which stretch of which take becomes which clip. The build also writes `child_dressed.glb`, which is the boy with these clips in place of his own. It is for looking, not for the game.

## What a clip is

- One GLB for each set of people: the skeleton at rest and its clips, with no mesh.
- 52 turning bones and the path of the hips. No twist bones, jaw or eyes. Bones that keep still have two keys.
- 30 keys a second, because the engine plays clips at that rate. Turns are stored in 8 bytes.
- It walks along +Z and keeps its travel. The engine measures the travel and matches the steps to the real speed.
- Labels `heel_l`, `ball_l`, `heel_r` and `ball_r` say when each part of a foot carries weight.

A clip stores each bone's turn inside its parent, so it fits any body with the same rest pose. A child and an adult share the names of clips, not the clips.

## How it is made

1. **Level the floor.** A camera setup is never quite level: the floor of one child falls 9 mm in every metre. A plane through all the places where a foot stood brings it to zero.
2. **Straighten.** For a loop, one whole stride is averaged out of the path. The curve of the room goes and the sway stays. A clip that is no loop is only turned, so that it leads along +Z.
3. **Close the loop.** The end of the stride turns gradually into the stride before it, which runs into the first frame. Nothing is stretched to fit. Legs and upper body can have different shares, `settle` and `settle_upper`: a child who still gains speed needs short ones for the legs.
4. **Carry over.** Limbs follow the captured directions. Back, neck and head follow how far the person leaves their own way of standing. Collarbones drop to the height the person's have while their arms hang: our rest pose holds the arms half up, and would shrug in every frame.
5. **Look ahead.** In a loop, hips, chest and head face along the path on average. A child who glanced aside once would otherwise do it for ever, and the engine takes the average of the hips as the way he goes.
6. **Rest the hands.** Markers give the hand a direction but hardly any roll. A free hand hangs in line with the forearm with its palm to the thigh, and keeps a third of the captured wrist's movement. The fingers lie together, half closed, the little finger most. This is `free` and `curl` in `clips.toml`, and every clip with idle hands uses it.
7. **Plant the feet.** Heel and ball are down when the captured ones are slow and low. A planted part is fixed to one spot. A foot that swivels is held at the heel or the ball it swivels on. The captured shoe is longer than our bare foot, so ours rolls up a little further to lift the ankle as high. `stay` holds a heel down for a least time.
8. **Reach.** The knees are solved from hip to ankle. Where a leg would not reach, the hips come down a few millimetres.
9. **Keep the arms out of the body.** The check uses rods for trunk and thighs, not the clothes, because the skin under clothes is cut away and the clothes move by themselves.

## The child's clips

Kinder-Gator 2.0 is an optical capture at 120 Hz with toe joints. We read the takes of all eight children. The files of one child differ in which way is up and some have a second, simpler skeleton; the reader handles the first and we skip the second. The record does not say which child is a boy, or how old each is. No child does everything well, so the clips come from three.

| Clip | From | Length | Goes | Worst / median slide | Size |
| --- | --- | --- | --- | --- | --- |
| `walk`, loop | child 008 | 0.81 s | 1.08 m, 1.33 m/s | 0.9 / 0.5 mm | 11.7 kB |
| `run`, loop | child 001 | 0.62 s | 1.62 m, 2.63 m/s | 1.7 / 0.4 mm | 10.8 kB |
| `set_off` | child 007 | 1.81 s | 1.26 m | 1.0 / 0.4 mm | 17.9 kB |
| `stop` | child 007 | 1.22 s | 0.30 m | 0.5 / 0.3 mm | 14.4 kB |
| `turn_left`, 180° | child 007 | 1.50 s | on the spot | 2.0 / 0.4 mm | 16.3 kB |
| `turn_right`, 180° | the same, mirrored | 1.50 s | on the spot | 2.0 / 0.3 mm | 16.3 kB |

The slide is that of a flat foot on his skin, read back from the file. No sole goes more than 2.7 mm under the floor.

**How they join.** `set_off` ends and `stop` starts as the left heel comes down, which is the first frame of `walk`. Go from `set_off` to the start of `walk`, and leave `walk` at its end for `stop`. A turn of less than 180° has no clip yet.

**Speeds.** At 1.4 m/s the engine plays the walk 5% faster. The boy's run is set to 3.3 m/s and the captured child ran 2.6 m/s in a room of a few metres, so at full speed the run plays 25% faster, at 244 steps a minute. A game speed of 2.8 to 3.0 m/s would look calmer.

**In the engine**, a small program put `child.glb` on the boy's own model, through `Motions::with`, and let `Character` move him. A file of clips without a mesh works as it is. The walk went 1.33 m/s and the run 2.63 m/s, both straight ahead. The engine's own measure of slide was at most 2.7 mm. In the turns it gives up to 8 mm, because it counts a foot that swivels as one that stands.

**What still looks wrong**, worst first:

- The face and eyes do not move.
- He comes to a stop and stands like a post. The idle clips will take over there.
- Both turns are the same recording, so they match like a mirror.
- The cloth hangs from the bones and does not swing.
- His knee bends about 10° more than the child's as it takes the weight in the walk.
