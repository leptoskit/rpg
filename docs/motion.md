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

1. **Straighten.** One whole stride is averaged out of the path. The curve of the room goes and the sway stays.
2. **Close the loop.** The second half of the stride turns gradually into the stride before it, which runs into the first frame. Nothing is stretched to fit.
3. **Carry over.** Limbs follow the captured directions. Back, neck and head follow how far the person leaves their own way of standing. Collarbones drop to the height the person's have while their arms hang: our rest pose holds the arms half up, and would shrug in every frame.
4. **Plant the feet.** Heel and ball are down when the captured ones are slow and low. A planted part is fixed to one spot. The captured shoe is longer than our bare foot, so ours rolls up a little further to lift the ankle as high.
5. **Reach.** The knees are solved from hip to ankle. Where a leg would not reach, the hips come down a few millimetres.
6. **Keep the arms out of the body.** The check uses rods for trunk and thighs, not the clothes, because the skin under clothes is cut away and the clothes move by themselves.

## The child's walk

Kinder-Gator 2.0 is good. It is an optical capture at 120 Hz with toe joints, not a Kinect. We read the walks of all eight children. The files of one child differ in which way is up and some have a second, simpler skeleton; the reader handles the first and we skip the second. The record does not say which child is a boy, or how old each is. Child 008 has hips at 0.70 m, so is somewhat taller than ours.

| | Child 008 | Our boy | Asked for |
| --- | --- | --- | --- |
| Two steps | 1.18 m | 1.08 m | 1.12 m |
| Steps a minute | 148 | 148 | 150 |
| Speed | 1.45 m/s | 1.33 m/s | 1.4 m/s |
| Fastest knee | 419°/s | 415°/s | |

At 1.4 m/s the engine plays it 5% faster, which gives 156 steps a minute.

**Numbers on his skin**, read back from the file: the worst slide of a flat foot is 0.9 mm and the median 0.3 mm. The deepest a sole goes under the floor is 1.0 mm. The clip has 0.81 s and 11.7 kB.

**In the engine**, a small program put `child.glb` on the boy's own model, through `Motions::with`, and let `Character` walk him. A file of clips without a mesh works as it is, and nothing had to change in the engine. He went 1.33 m/s, as the clip says, and the engine's own measure of slide was 2.0 mm on the left foot and 0.9 mm on the right. Its `find_contacts` puts the end of a heel's contact 50 to 90 ms later than our labels do, and agrees with the rest within 20 ms. The labels in the file are the ones it uses.

**What still looks wrong**, worst first: the face and eyes do not move. His arms hang a little further out than a child's would, because the captured child wore a suit with markers. His left heel leaves the ground early. The cloth hangs from the bones and does not swing. His knee bends about 10° more than the child's as it takes the weight.
