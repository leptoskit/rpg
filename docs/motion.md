# Movement

How we turn a recording of a real person into a clip that everyone shares. The choice of sources and the reasons are in [research/motion.md](research/motion.md). The code is in [art/motion](../art/motion). It needs Python with numpy, scipy and ezc3d, `unar` to open one archive, and Blender only to draw the films.

## Build

```sh
python art/motion/fetch.py                    # the pinned captures, into out/motion/raw
python art/motion/build.py child              # out/motion/child.glb, with a report beside it
blender -b -t 3 --factory-startup -P art/motion/film.py -- \
  out/motion/child_dressed.glb out/motion/films walk
```

[sources.toml](../art/motion/sources.toml) pins every file by address and SHA-256. [clips.toml](../art/motion/clips.toml) says which stretch of which take becomes which clip. The build also writes `child_dressed.glb`, which is the boy with these clips in place of his own. It is for looking, not for the game.

The game keeps `child_10.glb` intact and loads just the revised `flinch` from a separate file. With the pinned captures in `out/motion/raw`, build it in a scratch folder so the shared library stays in place. The game checks the SHA-256 in [people.rs](../crates/rpg_game/src/people.rs). This build used Python 3.13, NumPy 2.6.0, SciPy 1.18.1 and ezc3d 1.7.3 on Apple silicon.

```sh
work=$(mktemp -d)
ln -s "$PWD/out/motion/raw" "$work/raw"
python art/motion/build.py child flinch --art out/art/boy-real --out "$work"
sha256sum "$work/child.glb"
cp -n "$work/child.glb" out/motion/ready/child_flinch_2.glb
```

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
4. **Carry over.** Limbs follow the captured directions. Back, neck and head follow how far the person leaves their own way of standing. Collarbones drop to the height the person's have while their arms hang: our rest pose holds the arms half up, and would shrug in every frame. That needs a joint at the end of the collarbone. The rigs of Ohio State and our own fit to the markers of Notre Dame have theirs elsewhere, up to 40° off, so for those people `collar` sets them 7.65° below our own rest pose, by hand. Counted from the rest pose, it fits bodies whose shoulder joints sit at different heights.
5. **Look ahead.** In a loop, hips, chest and head face along the path on average. A child who glanced aside once would otherwise do it for ever, and the engine takes the average of the hips as the way he goes. `look` sets how far up or down a head looks on average, and `level` takes out a head held aside.
6. **Rest the hands.** Markers give the hand a direction but hardly any roll. A free hand hangs in line with the forearm with its palm to the thigh, and keeps a third of the captured wrist's movement. The fingers lie together, half closed, the little finger most. This is `free` and `curl` in `clips.toml`, and every clip with idle hands uses it. `loose` is for a hand that people look at: each finger hangs a little more closed than the one before, the thumb lies beside the first finger, and now and then the hand closes a little and opens again.
7. **Plant the feet.** Heel and ball are down when the captured ones are slow and low. A planted part is fixed to one spot. A foot that swivels is held at the heel or the ball it swivels on. The captured shoe is longer than our bare foot, so ours rolls up a little further to lift the ankle as high. `stay` holds a heel down for a least time. `closed` stands the feet of someone in a tight wrapper closer together, and turns the knees out to match.
8. **Reach.** The knees are solved from hip to ankle. Where a leg would not reach, the hips come down a few millimetres.
9. **Sit on our seat.** The recorded people sit on a chair that is never seen. The hips come down to the seat of this world instead, `seat` in `clips.toml`: 0.30 m for the boy, 0.41 m for a grown-up. The recordings stop when the seat takes the weight, so the last part, where he straightens up, is ours.
10. **Put the hands on something.** `hold` brings a palm to a thigh or a knee, or the fingers to the ground, and bends the arm to reach. It says when the hand arrives and leaves, and how far the fingers close. Someone whose arms are short for their height also bends down further.
11. **Stand about.** An idle clip starts and ends in the last pose of `stop`, named by `rest`. The feet stay where `stop` left them. For most clips we take only what moves about the person's average, and lay it on that pose, because each person stands in their own way. With `own` the clip goes over to the person's own stance for the time between.
12. **Share the arms.** Two people hold their arms in two ways, and a blend between their clips shows as a shrug. With `leaves` a clip starts with the arms of another clip's last pose, and with `joins` it ends with them. Trunk and legs stay as recorded.
13. **Shorten a step.** `stride` draws a walk together along the way it goes, so a foot that stood still still does. `heels` lowers how far the heels lift and the feet roll, and the hips bob less. Contacts are read before that, from the recording as it is.
14. **Turn a little.** No free recording has someone who stands and turns 45° or 90°: they all go half round, or turn as they walk. So head, back and arms come from a half turn and shrink with the angle, `share`, over a shorter time, `pace`. The steps are made by hand, in `steps`. They start in the feet of `stop` and end in the same feet, turned.
15. **Hand something over.** The two people of a handover were recorded together, but only down to the hips. So the legs stand as in `stop`, or sit as in `sit`, and `own = "arms"` takes only how trunk, head and arms move. A hold `on = "air"` brings the thing to one point in the air, so that the hands of a child and of a grown-up meet.
16. **Lay an arm over a walk.** A `[[layer]]` holds the bones of one arm, or only of its fingers. The arm is brought to where it carries, against the chest, and keeps a quarter of its swing.
17. **Breathe.** Markers hardly show a breath. `breaths` lifts chest and shoulders by hand, at a natural pace for the age.
18. **Keep the arms out of the body.** The check uses rods for trunk and thighs, not the clothes, because the skin under clothes is cut away and the clothes move by themselves.
19. **Kneel.** `kneel` in `clips.toml` has the times: when the heels come up, when each knee lands, when the feet turn over, when he sits. `kneel.py` makes the path of hips, knees and feet from them, and runs it backwards for getting up. While both knees are down the hips can only move as far as the thighs let them.

**Sources that are not BVH.** The people of Notre Dame come as skin markers. `markers.py` finds the joints between them, and levels the floor from the places where they stood. The rigs of Ohio State rest at odd angles, and `sources.py` turns them to a T-pose from a moment where the person stands straight.

## The child's clips

Kinder-Gator 2.0 is an optical capture at 120 Hz with toe joints. We read the takes of all eight children. The files of one child differ in which way is up and some have a second, simpler skeleton; the reader handles the first and we skip the second. The record does not say which child is a boy, or how old each is. No child does everything well, so the clips come from five. No free recording has a child who sits down, crouches or scratches a leg, so those come from grown-ups, with children for the parts where they only stay there.

| Clip | From | Length | Goes | Worst / median slide | Size |
| --- | --- | --- | --- | --- | --- |
| `walk`, loop | child 008 | 0.81 s | 1.08 m, 1.33 m/s | 0.9 / 0.5 mm | 11.7 kB |
| `run`, loop | child 001 | 0.62 s | 1.62 m, 2.63 m/s | 1.7 / 0.4 mm | 10.8 kB |
| `set_off` | child 007 | 1.81 s | 1.26 m | 1.0 / 0.4 mm | 17.9 kB |
| `stop` | child 007 | 1.22 s | 0.30 m | 0.5 / 0.3 mm | 14.4 kB |
| `turn_left`, 180° | child 007 | 1.50 s | on the spot | 2.0 / 0.4 mm | 16.3 kB |
| `turn_right`, 180° | the same, mirrored | 1.50 s | on the spot | 2.0 / 0.3 mm | 16.3 kB |
| `turn_left_45`, `turn_right_45` | child 007, the steps by hand | 1.10 s | on the spot | 0.1 mm worst | 13.7 kB each |
| `turn_left_90`, `turn_right_90` | the same | 1.45 s | on the spot | 0.3 mm worst | 16.0 kB each |
| `sit_down` | adult AB01, Notre Dame | 1.96 s | 0.18 m back | 0.2 / 0.2 mm | 31.7 kB |
| `sit`, loop | the same, with the back, head and arms of child 001 | 8.00 s | on the spot | 0.0 / 0.0 mm | 45.9 kB |
| `get_up` | adult AB01, Notre Dame | 1.81 s | 0.20 m | 0.1 / 0.1 mm | 30.0 kB |
| `crouch_down` | adult Male 1, Ohio State | 1.70 s | on the spot | 1.0 mm worst | 28.7 kB |
| `crouch`, loop | the same, with the back, head and arms of child 006 | 5.50 s | on the spot | 0.0 mm | 33.8 kB |
| `crouch_up` | adult Male 1, Ohio State | 1.75 s | 0.05 m | 0.2 mm worst | 28.7 kB |
| `pick_up` | adult AB04, Notre Dame | 2.70 s | on the spot | 0.3 mm worst | 41.1 kB |
| `put_down` | AB04 | 2.90 s | on the spot | 0.2 mm worst | 43.6 kB |
| `give` | adult P15, Cornell | 2.65 s | on the spot | 0.1 mm worst | 31.2 kB |
| `take` | P15 | 2.65 s | on the spot | 0.1 mm worst | 31.2 kB |
| `carry_right`, `carry_left`, layers | the arms of `walk`, by hand | as `walk` | – | – | 3.4 kB each |
| `grip_right`, `grip_left`, layers | by hand | as `walk` | – | – | 2.1 kB each |
| `idle`, loop | child 006 | 5.50 s | on the spot | 0.1 / 0.1 mm | 36.3 kB |
| `idle_shift`, loop | child 001 | 8.40 s | on the spot | 0.1 / 0.1 mm | 51.6 kB |
| `idle_look`, loop | adult Female 1, Ohio State | 15.50 s | on the spot | 0.2 / 0.1 mm | 89.1 kB |
| `idle_scratch_arm`, loop | child 005, the scratching by hand | 6.50 s | on the spot | 0.1 / 0.1 mm | 64.9 kB |
| `idle_scratch_leg`, loop | adult Female 1, Ohio State | 5.60 s | on the spot | 0.3 / 0.2 mm | 77.0 kB |
| `flinch` | child 006 | 0.90 s | on the spot | 0.1 / 0.1 mm | 18.2 kB |

The slide is that of a flat foot on his skin, read back from the file. No sole goes more than 2.7 mm under the floor.

**How they join.** `set_off` ends and `stop` starts as the left heel comes down, which is the first frame of `walk`. Go from `set_off` to the start of `walk`, and leave `walk` at its end for `stop`. The turns of 45° and 90° start and end in the pose of `stop` to within half a degree, so any idle, or another turn, can follow at once. For a half turn, two of 90° keep the feet cleaner than `turn_left` and `turn_right`. `sit_down`, `sit` and `get_up` share one pose, and so do `crouch_down`, `crouch` and `crouch_up`: any of them can be left at its end for the next. No bone jumps more than 4°. Stand him with his back to the seat, 0.18 m in front of where his hips will be.

The five idles all start and end where `stop` ends. Play `idle` most of the time and one of the others now and then, each once through.

**What is made by hand.** No recording has these, so they are ours:

- the breath in every idle;
- nearly all of `flinch`. When Uyai closes her fingers on his wrapper, he shrugs, lifts his chin and pulls his hips 3 cm away. His left hand draws back to clear her wrist, then curves around his hip. The right hangs loose. After 0.18 s the game turns his eyes and head towards hers. He keeps looking briefly as she leaves unless the player moves, acts or enters dialogue. Only the small movements of a standing child are recorded.
- the whole arm scratch in `idle_scratch_arm`, both arms and the look down at it. Child 005 only stands and shifts;
- where the hands land in `idle_scratch_leg`, and the strokes. The person in the recording bends down to her foot with both hands;
- the feet in `sit`: the left one swings twice, then the right one moves a little;
- the feet in every idle, which stand as `stop` left them;
- every step of the turns of 45° and 90°.

**Hands.** Labels `hand_l` and `hand_r` say when a hand bears on something, `hand_r` also while it closes round something small. The rest is under [Things in the hand](#things-in-the-hand).

**Speeds.** At 1.4 m/s the engine plays the walk 5% faster. The boy's run is set to 3.0 m/s and the captured child ran 2.6 m/s in a room of a few metres, so at full speed the run plays 14% faster, at 222 steps a minute. A game speed of 2.8 to 3.0 m/s would look calmer.

**In the engine**, a small program put `child.glb` on the boy's own model, through `Motions::with`, and let `Character` move him. A file of clips without a mesh works as it is. The walk went 1.33 m/s and the run 2.63 m/s, both straight ahead. The engine's own measure of slide was at most 2.7 mm. In the turns it gives up to 8 mm, because it counts a foot that swivels as one that stands.

**What still looks wrong**, worst first:

- The face and eyes do not move.
- When he bends down to scratch his leg, his back is nearly level. The recorded woman bends from the hips, and a child would sooner lift the leg.
- In the idles only the heels and balls of the feet are held. His toes never curl or spread.
- Turns to the left and to the right are the same recording, so they match like a mirror.
- In the turns of 180° his heels come 21 mm into each other for a moment, at 0.93 s. He stands narrower than the child who was recorded.
- The cloth hangs from the bones and does not swing.
- When he crouches he keeps his heels down, as children do. The grown-up in the recording stood on his toes.
- When he sits, the cloth over his lap has nothing under it and keeps the shape of a skirt.
- His knee bends about 10° more than the child's as it takes the weight in the walk.

## Things in the hand

These are for something as small as a bush mango, 6 × 8 × 5 cm, in the right hand. The boy, Dad and Mum all have them.

**One label for the moment.** `passes` is the instant when the thing changes hands, leaves the ground or is set down. Attach it or let it go there. `extras.load` of each clip also gives the bone and the place in the palm.

**Two people, one clock.** `give` and `take` last 2.65 s and pass at 1.50 s, for everyone, so start both at the same time. Any giver goes with any taker. The boy's `give` and a grown-up's `take` are two people from one recording, and so are a grown-up's `give` and the boy's `take`. The thing passes 0.92 m above the ground, about the height of the boy's chest, and a grown-up bends down for it. Each looks at the thing first, and then at the other's face for a moment. They stand face to face. From hips to hips it is:

| | the boy | Dad, standing | Dad, sitting | Mum, standing | Mum, sitting |
| --- | --- | --- | --- | --- | --- |
| the boy | 0.74 m | 0.83 m | 0.89 m | 0.79 m | 0.84 m |

At these distances no finger goes into the other person's hand, from the time the hands are near until they are apart. Dad and Mum stand 0.94 m apart. Closer than that their thumbs go into each other by 9 mm.

`give_sit` and `take_sit` are for a grown-up who sits, with the left hand on the knee. They start and end in `sit`. All the others start and end in `stop`.

**Carrying is a layer.** `carry_right` and `carry_left` hold one arm bent, with the palm up in front of the belly. `grip_right` and `grip_left` only close the fingers, for a thing in a hanging hand. Each has `extras.layer` and channels for those bones alone. Play a layer over any other clip, at the same phase as that clip, from 0 to 1: then the arm sways with the steps in a walk and hardly moves while he stands. The carrying arm stays at least 9 mm clear of the body over every walk, run, turn and start, over `stop`, and over every idle but `idle_scratch_leg`. Fade it out before he bends, crouches, sits down or gets up: there it would go up to 11 cm into the thighs. Over `sit` it rests in the lap, up to 3 cm deep for the boy's right arm and 1 cm for Mum's left.

**What is made by hand:** the whole carrying arm but for its sway, the legs in `give` and `take`, the glance at the thing and the one at the face, the point where the hands meet, the bend of the grown-up toward the boy, and the left hand on the knee in `pick_up` and `put_down`. The recorded people passed a box the size of a book, not a fruit, and they were quicker: we play them at 0.83 of their speed. In the recordings behind `put_down` the person picks something up. The body does the same, and our hand opens instead of closing.

## A basket in both hands or on the head

These are for the smaller basket of the village, `basket_path`: 0.43 m wide and 0.32 m tall. The boy and Mum lift it, carry it in front and set it down. Mum and Dad also put it on the head, walk and wait with it, and take it off again. Dad has the first three as well, because the basket has to be in front of him before it goes up.

| Clip | Who | From | Length | `passes` | Worst / median slide | Size |
| --- | --- | --- | --- | --- | --- | --- |
| `lift` | the boy | Male 2, Ohio State | 4.40 s | 2.35 s | 0.2 / 0.1 mm | 66.0 kB |
| | Mum | Male 1 | 3.20 s | 1.45 s | 0.1 / 0.1 mm | 50.0 kB |
| | Dad | Male 1 | 3.20 s | 1.45 s | 0.1 / 0.1 mm | 50.0 kB |
| `set_down` | the boy | Male 2 | 2.76 s | 1.70 s | 0.4 / 0.3 mm | 44.3 kB |
| | Mum | Female 1 | 3.25 s | 1.80 s | 0.4 / 0.2 mm | 51.1 kB |
| | Dad | Male 2 | 2.40 s | 1.45 s | 0.5 / 0.5 mm | 39.5 kB |
| `to_head` | Mum | Female 1 | 2.90 s | 1.60 s | 0.1 / 0.1 mm | 43.5 kB |
| | Dad | Male 1 | 2.35 s | 1.45 s | 0.1 / 0.1 mm | 36.6 kB |
| `from_head` | Mum | Female 1 | 2.60 s | 1.00 s | 0.1 / 0.1 mm | 39.8 kB |
| | Dad | Male 1 | 2.25 s | 0.85 s | 0.1 / 0.1 mm | 35.7 kB |
| `walk_head`, loop, 0.96 m | Mum | Female 1 | 1.13 s, 0.85 m/s | – | 0.5 / 0.3 mm | 14.1 kB |
| `walk_head`, loop, 1.15 m | Dad | Male 1 | 1.18 s, 0.97 m/s | – | 1.1 / 0.3 mm | 14.3 kB |
| `wait_head`, loop | Mum | Female 1 | 5.60 s | – | 0.1 / 0.1 mm | 37.1 kB |
| `wait_head`, loop | Dad | Male 1 | 9.00 s | – | 0.1 / 0.1 mm | 55.0 kB |
| `carry_front`, layer | all three | both arms, by hand | – | – | – | 5.4 kB each |
| `steady_right`, layer over `walk_head` | Mum, Dad | the right arm, by hand | as `walk_head` | – | – | 4.0 kB each |
| `steady_right_still`, layer over `wait_head` | Mum, Dad | the same | as `wait_head` | – | – | 8.9 and 12.5 kB |

**The order.** `lift`, then `carry_front` over any walk or idle, then `set_down`. For the head: `lift`, `to_head`, then `wait_head` or `walk_head`, then `from_head` and `set_down`. All the clips on the spot start and end in the feet and hips of `stop`. Put `steady_right` over `walk_head` for one hand on the load, and leave it out for none. `to_head` ends and `from_head` starts with the right hand still up.

**Where the basket is.** `extras.load` gives each stretch in which the basket hangs from one bone: `spine_03` in front, `Head` on the head. Between those it is on its way, and `extras.path` has its place 15 times a second, in the clip's own space: time, place, and turn as a quaternion. `passes` is when it leaves the ground, touches the ground, comes to rest on the head or leaves the head. Before `lift` its middle stands on the ground in front of the ankles: 0.45 m for the boy, 0.51 m for Mum and 0.53 m for Dad.

**Fade `carry_front` out before he bends.** Over any other clip that goes down it would push the arms up to 9 cm into the thighs. `lift` and `set_down` do their own bending.

**How it is made.** No open recording has a person who carries a load on the head; we looked. The recorded people lift a box from the ground, or up to a shelf, and put a box down. So we first give the basket a path and turn the body toward it, and then the hands follow the basket: `loads.py` does this. A grip is a place on the basket and an open hand. The boy's palms go under its base with the fingers up its sides, because his arms are too short to reach round it. The hands hold the sides at the ground and on the head.

`walk_head` is an ordinary recorded walk in which we take the movement away from the head and give it to the legs. The head keeps 0.22 of the sway that was recorded, the hips come down by 12 to 15 mm, the steps are shorter, and the knees and hips make up the difference. This is the whole range of movement over one loop, up and down, side to side, and forward and back:

| | Head in the plain walk | Head in `walk_head` |
| --- | --- | --- |
| Mum | 31, 37, 13 mm | 6, 6, 4 mm |
| Dad | 23, 76, 12 mm | 4, 12, 2 mm |

Her head turns by 6° in all, and tips by less than 1°. Her hips still go 42 mm from side to side. The steadying hand stays within 0.1 mm of its place on the basket.

**What is recorded and what is ours**

| | Recorded | Ours |
| --- | --- | --- |
| `lift`, `set_down` | the bend, the legs, the weight, the timing, and the head but for the boy's glances | the path of the basket, both arms from the shoulder down while they hold it, the fingers, a deeper bend near the ground, the boy's glances |
| `to_head`, `from_head` | the back, the legs, the timing | the path of the basket, both arms, the fingers, and a level head while the load is on it |
| `walk_head` | the steps and the swing of the free arms | the still head and upper back, the lower hips, the shorter steps |
| `wait_head` | the shift of weight | the level head, the breath |
| the three layers | – | all of it |

**What still looks wrong**, worst first:

- The boy's chin and Mum's cheek touch the rim of the basket for a moment, near the ground: the boy at 2.6 s in `lift` and 1.1 s in `set_down`, Mum at 1.3 s in `set_down`.
- The folds of the wrappers go into the basket for a moment in `lift`. The cloth hangs from the bones and does not give way.
- In `set_down` the hands leave the basket 21 to 30 mm early, as they let go.
- On the head the basket stands right on the hair, up to 11 mm deep. There is no head pad. A ring of cloth, as people really use, would hide that and lift the basket: move the load up by its height.
- Hands press up to 12 mm into the cane, because the hand is stiffer than a real one.
- The basket weighs nothing: nobody leans back against it. The recorded box was light.
- The face and eyes do not move.

## Kneeling

For the shy leaves in the first quest. The boy goes down on both knees, sits back on his heels, touches the ground, lifts a clod out with both hands, and gets up.

| Clip | Trunk, head and arms from | Length | Marks | Size |
| --- | --- | --- | --- | --- |
| `kneel_down` | Male 1, Ohio State | 1.30 s | right knee down 0.66 s, left 0.72 s | 24.2 kB |
| `kneel_idle`, loop | child 001 | 8.00 s | – | 49.6 kB |
| `kneel_reach` | adult AB04, Notre Dame | 3.20 s | `touches` 1.30 to 2.05 s | 35.8 kB |
| `kneel_scoop` | Male 2, Ohio State | 4.40 s | `passes` 2.45 s | 61.3 kB |
| `kneel_up` | Male 1, Ohio State | 1.46 s | right knee up 0.95 s, left 1.00 s | 26.3 kB |
| `carry_cupped`, layer | by hand | as `walk` | – | 7.0 kB |

A flat foot slides 0.3 mm at the most, and a knee on the ground does not move at all. The lowest skin of legs and feet is on the ground to within 0.1 mm in every frame. The clips join to within 0.2°, and to `stop` within 0.5°.

**The order.** `kneel_down` starts and `kneel_up` ends in the pose of `stop`. The others start in the last pose of `kneel_down`, and `kneel_idle` and `kneel_reach` end there too. `kneel_scoop` ends with both palms under the clod in front of his belly. From there on, lay `carry_cupped` over `kneel_idle`, `kneel_up`, any walk or any idle. It stays at least 13 mm clear of his body over all of those but `idle_scratch_leg`. Fade it out before he bends or reaches: there it would go up to 8 cm into the thighs. From the end of `kneel_scoop` to the layer the arms turn by up to 19°, so give that fade a quarter of a second.

**Where the plant is.** He goes forward as he kneels, because no foot steps back. All of these are metres ahead of where his hips are while he stands:

| | Ahead |
| --- | --- |
| the front of his knees | 0.34 |
| the palm in `kneel_scoop` | 0.45 |
| the palm in `kneel_reach` | 0.47, and the fingertips 0.55 |

So stand him with the middle of the plant 0.45 m ahead. At 0.35 m his knees would press against it.

**Labels.** `knee_l` and `knee_r` say when each knee bears on the ground. The right one lands 0.06 s before the left. In `kneel_reach`, `touches` is while the hand is on the ground. In `kneel_scoop`, `passes` is when the clod leaves the ground, and `extras.load` hangs it from `hand_r`. The fingers go up to 2 cm into the earth beside the clod before that. The ground has to be soft there.

**What is recorded and what is ours.** No free recording has a person who kneels on both knees and sits on the heels. We read the crouches of Ohio State, and a set of factory work on Zenodo whose "kneel" is only half a squat. So the legs are ours in all five clips: `kneel.py` makes the path of the hips, puts each knee on one spot, and turns the feet over from the toes to their backs.

| | Recorded | Ours |
| --- | --- | --- |
| `kneel_down` | how the back and head bend, 0.65 of it, and the arms as he goes down | hips, legs and feet, the hands on the thighs, the look down (his head hangs 32° forward at the end), forearms 6° further apart |
| `kneel_idle` | the shift of the hips, 0.3 of it, back, head and shoulders | the breath, the hands, the legs |
| `kneel_reach` | the bend of the back and head, 0.6 of it, and its timing | the bow from the hips, the right arm, the left hand on the thigh, a touch held 0.5 s longer |
| `kneel_scoop` | the bend of the back and head, 0.35 of it | the bow from the hips, both arms and hands |
| `kneel_up` | the back, head and arms, 0.8 of the bend | hips, legs and feet |
| `carry_cupped` | the sway of the arms, 0.15 of it | all else |

**Why both knees at once.** One knee after the other opens the wrapper to the front. So he sinks between his feet, with his knees as far apart as his hips, 11 cm.

**What still looks wrong**, worst first:

- Going down he sinks between his feet like a grown-up in good training, the knees never apart. That is for the wrapper. Many children would put one knee down first.
- In `kneel_idle` hands, knees and feet stay exactly where they are. A child would sooner or later move a foot.
- The clod in the films is a smooth lump that hangs in the air at palm height before he lifts it. In the game the earth has to give way under the hands.
- In `kneel_scoop` the hands go in beside the clod and under it. They do not dig, and no finger works by itself.
- His right forearm brushes his side in `kneel_reach`, at 0.6 s.
- The wrapper in the films hangs from the bones. It stays closed in front and behind, but the cloth over his lap has nothing under it. The game's own cloth has not been tried on these clips.
- The face and eyes do not move.

## Dad's clips

`python art/motion/build.py adult` makes them on Dad's fitted skeleton, `dad_fitted_skeleton_L0.glb`. They have the same names as the child's where both have one.

| Clip | From | Length | Goes | Worst / median slide | Size |
| --- | --- | --- | --- | --- | --- |
| `walk`, loop | Male 1, Ohio State | 1.13 s | 1.35 m, 1.19 m/s | 0.4 / 0.2 mm | 13.4 kB |
| `walk_wrapped`, loop | the same take, 0.9 of the stride | 1.13 s | 1.21 m, 1.07 m/s | 0.4 / 0.2 mm | 13.5 kB |
| `set_off` | Male 1 | 2.30 s | 1.39 m | 1.7 / 0.6 mm | 20.1 kB |
| `stop` | Male 1 | 2.33 s | 1.06 m | 1.4 / 1.0 mm | 20.3 kB |
| `idle`, loop | Male 1 | 9.00 s | on the spot | 0.1 / 0.1 mm | 54.8 kB |
| `idle_look`, loop | Male 1 | 15.50 s | on the spot | 0.1 / 0.1 mm | 89.1 kB |
| `turn_left`, 180° | AB01, Notre Dame | 3.05 s | on the spot | 2.1 / 0.4 mm | 25.2 kB |
| `turn_right`, 180° | AB01 | 3.10 s | 0.08 m | 0.8 / 0.2 mm | 25.2 kB |
| `turn_left_45`, `turn_right_45` | AB01, the steps by hand | 1.30 s | on the spot | 0.2 mm worst | 14.8 kB each |
| `turn_left_90`, `turn_right_90` | the same | 1.90 s | on the spot | 0.2 mm worst | 18.5 kB each |
| `sit_down` | AB01 | 1.96 s | 0.26 m back | 0.3 / 0.2 mm | 31.7 kB |
| `sit`, loop | AB01, with the back, head and arms of Male 1 | 9.00 s | on the spot | 0.2 / 0.1 mm | 52.8 kB |
| `sit_look`, loop | the same | 9.00 s | on the spot | 0.1 / 0.1 mm | 54.9 kB |
| `get_up` | AB01 | 1.81 s | 0.29 m | 0.2 / 0.2 mm | 30.0 kB |
| `pick_up` | AB01 | 3.00 s | on the spot | 0.2 mm worst | 44.8 kB |
| `put_down` | AB01 | 3.20 s | on the spot | 0.2 mm worst | 47.4 kB |
| `give` | P16, Cornell | 2.65 s | on the spot | 0.1 mm worst | 31.1 kB |
| `take` | P16 | 2.65 s | on the spot | 0.1 mm worst | 31.1 kB |
| `give_sit`, `take_sit` | P16, on the legs of `sit` | 2.65 s | on the spot | 0.1 mm worst | 31.4 kB each |
| `carry_right`, `carry_left`, layers | the arms of `walk`, by hand | as `walk` | – | – | 3.7 kB each |
| `grip_right`, `grip_left`, layers | by hand | as `walk` | – | – | 2.1 kB each |

**How they join.** `stop`, `idle` and `idle_look` share one pose, and so do `sit_down`, `sit`, `sit_look` and `get_up`. Go from `set_off` to the start of `walk`, and leave `walk` at its end for `stop`. Stand him with his back to the seat, 0.26 m in front of where his hips will be. The seat is 0.41 m high.

`walk_wrapped` is for whoever wears a long wrapper. It has the steps of `walk` at the same moments, so the two blend, and `set_off` and `stop` go with either.

**What is made by hand:** the shorter stride and lower heels of `walk_wrapped`, the breath in every loop on the spot, the feet in the idles, the right foot that moves once in `sit`, the hands on his thighs, the last part of sitting down and the first of getting up, the height of the collarbones, and the arms at the ends of the turns and of `sit_down` and `get_up`, as `leaves` and `joins` say.

**What still looks wrong**, worst first:

- The face and eyes do not move.
- `idle_look` and `sit_look` look left, right, up and down in turn, because the person was asked to. Play them seldom.
- From `walk` into `stop` his head turns 12°.

## A man who fights

`python art/motion/build.py fighter` makes these on Dad's fitted skeleton. They are for grown men only. Build them for no child. He fights with the left foot and the left hand in front.

| Clip | What he does | Take | Length | Goes | Worst / median slide | Size |
| --- | --- | --- | --- | --- | --- | --- |
| `guard_up` | from standing into the guard | D1_StandToReady | 2.00 s | 0.25 m back, 0.13 m left | 1.2 / 0.5 mm | 18.4 kB |
| `guard`, loop | waits in the guard, light on his feet | E8_Bounce | 4.00 s | on the spot | 0.3 / 0.3 mm | 27.4 kB |
| `guard_down` | back to standing | D4_ReadyToRelax | 2.60 s | 0.27 m back, 0.12 m left | 0.8 / 0.1 mm | 21.7 kB |
| `step_forward` | a step in the guard | E3_Advance | 1.05 s | 0.57 m forward | 1.2 / 0.3 mm | 13.2 kB |
| `step_back` | the same | E5_Retreat | 1.05 s | 0.47 m back | 0.8 / 0.3 mm | 13.2 kB |
| `step_left` | the same | E10_SideStepRight | 1.10 s | 0.12 m back, 0.74 m left | 1.4 / 0.9 mm | 13.5 kB |
| `step_right` | the same | E9_SideStepLeft | 1.10 s | 0.15 m forward, 0.69 m right | 1.1 / 0.5 mm | 13.5 kB |
| `punch_straight` | right fist, from the back foot | E3_CrossLeft | 1.30 s | on the spot | 1.0 / 0.1 mm | 14.7 kB |
| `punch_hook` | left fist, round to the head | E6_HookRight | 1.35 s | on the spot | 0.3 / 0.1 mm | 14.9 kB |
| `punch_body` | right fist, low, to the ribs | E9_BodyHookLeft | 1.20 s | on the spot | 1.6 / 0.9 mm | 14.2 kB |
| `dodge_left` | the upper body leans away, the feet stay | E20_DodgeRight | 1.40 s | on the spot | 0.7 / 0.1 mm | 15.0 kB |
| `dodge_right` | the same | E19_DodgeLeft | 1.35 s | on the spot | 0.6 / 0.2 mm | 14.5 kB |
| `dodge_back` | a quick step back | E5_Retreat | 0.65 s | 0.47 m back | 0.6 / 0.2 mm | 11.0 kB |
| `duck_left` | under a blow and out to the side | E22_DuckRight | 1.15 s | 0.30 m forward, 0.54 m left | 1.1 / 0.3 mm | 13.8 kB |
| `duck_right` | the same | E21_DuckLeft | 1.25 s | 0.17 m forward, 0.56 m right | 1.2 / 0.2 mm | 14.5 kB |
| `block` | forearm, in front of chest and face | E17_BlockMiddleHigh | 1.80 s | 0.15 m back | 1.8 / 0.5 mm | 17.7 kB |
| `block_high` | left forearm over the head | E13_BlockRightHigh | 1.60 s | on the spot | 0.7 / 0.2 mm | 16.6 kB |
| `hit_light` | the head snaps aside | E8_Bounce | 0.90 s | on the spot | 0.0 / 0.0 mm | 12.6 kB |
| `hit_heavy` | folds over the blow and gives a step | E5_Retreat | 1.45 s | 0.48 m back | 0.6 / 0.3 mm | 16.0 kB |
| `throw_spear` | right hand, over the shoulder | S6_DP_13_O | 2.10 s | on the spot | 1.0 / 0.4 mm | 28.8 kB |
| `get_up_ground` | from lying on his front to a crouch | A10_LieToCrouch | 2.60 s | his hips 0.91 m back and 0.43 m left, over his feet | 0.9 / 0.6 mm | 40.5 kB |
| `crouch_to_guard` | from that crouch into the guard | D13_CrouchToReady | 2.25 s | 0.17 m forward | 1.1 / 0.2 mm | 28.3 kB |

Takes named `A`, `D` and `E` are from Male 2 of Ohio State, one man. He leads with his right side, so all of them are mirrored: his `DodgeRight` is our `dodge_left`. The throw is from subject 6 of Ozkaya and others, who throws a ball.

**The marks.** Times in seconds. `hits` is when the fist can land. `clear` is when the head is out of the way of a straight blow. `guards` is when the arm is where a blow would come. `passes` is when the spear leaves the hand. `open` is when the game may break the clip off, and `next` is when he is back enough to begin another.

| Clip | What counts | Can be broken off | The next may start |
| --- | --- | --- | --- |
| `guard_up` | – | 0.00–2.00 | 1.50 |
| `guard_down` | – | 0.00–2.60 | – |
| `step_forward` | – | 0.00–1.05 | 1.05 |
| `step_back` | – | 0.00–1.05 | 0.75 |
| `step_left` | – | 0.00–1.10 | 0.75 |
| `step_right` | – | 0.00–1.10 | 0.75 |
| `punch_straight` | `hits` 0.27–0.43 | 0.00–0.13, 0.85–1.30 | 0.85 |
| `punch_hook` | `hits` 0.47–0.60 | 0.00–0.27, 1.10–1.35 | 1.10 |
| `punch_body` | `hits` 0.40–0.53 | 0.00–0.20, 0.95–1.20 | 0.95 |
| `dodge_left` | `clear` 0.23–1.00 | 0.60–1.40 | 0.60 |
| `dodge_right` | `clear` 0.33–1.00 | 0.60–1.35 | 0.60 |
| `dodge_back` | `clear` 0.30–0.65 | 0.50–0.65 | 0.50 |
| `duck_left` | `clear` 0.20–0.60 | 0.85–1.15 | 0.85 |
| `duck_right` | `clear` 0.30–0.65 | 1.05–1.25 | 1.05 |
| `block` | `guards` 0.27–0.93 | 1.60–1.80 | 1.60 |
| `block_high` | `guards` 0.37–1.05 | 1.50–1.60 | 1.50 |
| `hit_light` | – | 0.55–0.90 | 0.55 |
| `hit_heavy` | – | 0.90–1.45 | 0.90 |
| `throw_spear` | `passes` 0.78 | 0.00–0.50, 1.70–2.10 | 1.70 |
| `get_up_ground` | – | 2.40–2.60 | 2.40 |
| `crouch_to_guard` | – | 0.00–2.25 | 1.50 |

**How they join.** Everything but `get_up_ground` starts or ends in one pose, the first of `guard`, so any clip can follow any other. For a chain, start the next one at `next` with a blend of about 0.15 s: his feet are then within 6 cm of the guard. Blending earlier makes them slide. `guard_up` starts in the pose of `stop`, and `guard_down` ends in it. `get_up_ground` runs into `crouch_to_guard`.

**What the fist does.** The straight punch reaches 0.94 m in front of the hips and 5.6 m/s. The hook goes 8.6 m/s and the body punch 9.4 m/s. The dodges take the head 26 and 28 cm aside, and the ducks bring it 26 and 33 cm down.

**The spear.** `extras.path` has its place until he lets go, in the clip's own space. From `passes` on it is the game's: throw it from there, the way it points. It was 1.55 m long and 28 mm thick here.

**What is recorded and what is ours**

| | Recorded | Ours |
| --- | --- | --- |
| guard, steps, punches, dodges, ducks, blocks | the whole body, the feet, the timing | the shared pose at both ends, 0.25 to 0.5 s of going into it, the fists, a little more room between arms and body |
| `dodge_back` | a step back | played at 0.65 of its time |
| `hit_light`, `hit_heavy` | the steps under them | **the blow itself**: how head, trunk and arms are thrown and swing back |
| `throw_spear` | the throw of a ball: legs, trunk and arm | the spear, how it points, the grip, the guard at both ends |
| `get_up_ground`, `crouch_to_guard` | the whole body | where the hands press on the ground |

**What is missing, because no free recording has it:**

- a roll, forward or to the side;
- a fall;
- drawing a bow;
- a man who is really hit. Our two are made by hand on recorded steps.

We looked through Ohio State, Zenodo and figshare. The one large set with falls is for non-commercial use only. One set with people who are startled comes as a single file of 25 GB. The catalogue has a CC0 set with a roll, deaths and a bow, `mesh2motion-human-combat`, but an animator drew it, and it would show beside these.

**What still looks wrong**, worst first:

- `hit_light` and `hit_heavy` are a calculated jolt. The feet do not answer the blow.
- He throws a ball, not a spear: the elbow whips more than it should with a long shaft, and at 0.13 s the shaft runs 7 mm into the left forearm.
- In `get_up_ground` the right knee is up to 33 mm in the ground while he lies and as he rises, under the wrapper. His left hand is up to 34 mm above it at moments when it should press.
- The straight punch is a light one. The man boxed the air.
- In the long stance of `punch_straight` and `punch_body` his bent knee pokes through the front of the wrapper. The films bind the cloth to the bones; the game's own cloth has not been tried.
- In `dodge_right` and `duck_right` the front hand drops to the belly and leaves the face open, as recorded.
- After a punch he stays turned for about 0.3 s before he comes back, as recorded.
- He fights in a long wrapper. The cloth follows the legs and does not swing.
- The face and eyes do not move.

## Mum's clips

`python art/motion/build.py mum` makes them on her model, `mum/eyes2/mum_L0.glb`. Names, labels and clocks are Dad's, so the game can treat them alike. She has every clip that he has.

**Who was recorded.** Female 1 of Ohio State is a woman. For the others the sets do not say. AB09 of Notre Dame is the smallest of ten people, 1.56 m, and P16 of Cornell is 1.64 m. None of the open sets we looked through has someone named as a woman who sits down on a chair, gets up or hands something over.

| Clip | From | A woman? | Length | Goes | Worst / median slide | Size |
| --- | --- | --- | --- | --- | --- | --- |
| `walk_wrapped`, loop | Female 1, 0.79 of the stride | yes | 1.08 s | 1.01 m, 0.93 m/s | 0.6 / 0.4 mm | 13.5 kB |
| `walk`, loop | Female 1 | yes | 1.17 s | 1.28 m, 1.09 m/s | 1.0 / 0.5 mm | 13.9 kB |
| `set_off` | Female 1 | yes | 2.27 s | 1.24 m | 0.6 / 0.2 mm | 20.0 kB |
| `stop` | Female 1 | yes | 2.18 s | 0.97 m | 0.7 / 0.3 mm | 19.4 kB |
| `idle`, loop | Female 1 | yes | 5.60 s | on the spot | 0.1 / 0.1 mm | 56.8 kB |
| `idle_look`, loop | Female 1 | yes | 7.50 s | on the spot | 0.1 / 0.1 mm | 46.8 kB |
| `turn_left`, 180° | AB09 | not known | 3.60 s | 0.05 m | 1.0 / 0.2 mm | 28.2 kB |
| `turn_right`, 180° | AB09 | not known | 2.70 s | 0.06 m | 0.7 / 0.5 mm | 22.9 kB |
| `turn_left_45`, `turn_right_45` | AB09, the steps by hand | not known | 1.30 s | on the spot | 0.2 mm worst | 14.9 kB each |
| `turn_left_90`, `turn_right_90` | the same | not known | 1.90 s | on the spot | 0.3 mm worst | 18.5 kB each |
| `sit_down` | AB09 | not known | 2.00 s | 0.27 m back | 0.1 / 0.1 mm | 32.1 kB |
| `sit`, loop | the legs of AB09; back, head and arms of Female 1 | upper body | 6.40 s | on the spot | 0.1 / 0.0 mm | 41.1 kB |
| `sit_look`, loop | the same | upper body | 7.50 s | on the spot | 0.1 / 0.0 mm | 46.9 kB |
| `get_up` | AB09 | not known | 1.81 s | 0.29 m | 0.2 / 0.2 mm | 30.0 kB |
| `pick_up` | AB09 | not known | 3.06 s | on the spot | 0.1 mm worst | 45.6 kB |
| `put_down` | AB09 | not known | 3.06 s | on the spot | 0.1 mm worst | 45.6 kB |
| `give`, `take` | P16, Cornell | not known | 2.65 s | on the spot | 0.1 mm worst | 31.2 kB each |
| `give_sit`, `take_sit` | P16, on the legs of `sit` | not known | 2.65 s | on the spot | 0.1 mm worst | 31.3 kB each |
| `carry_right`, `carry_left`, layers | the arms of `walk`, by hand | yes | as `walk` | – | – | 3.7 kB each |
| `grip_right`, `grip_left`, layers | by hand | – | as `walk` | – | – | 2.1 kB each |

**How they join.** As Dad's do. `walk_wrapped` is her main walk. It has the steps of `walk` at the same share of the loop, so the two blend. Stand her with her back to the seat, 0.27 m in front of where her hips will be. The seat is 0.41 m high.

**What is made by hand:** all that is by hand in Dad's clips, but for the foot that moves in his `sit`, and

- the shorter stride of `walk_wrapped`. The recorded woman wore a suit with markers and took long steps;
- her feet in `sit_down`, `sit`, `sit_look` and `get_up`, 7 cm closer together than recorded. Her ankles are 19 cm apart and the middles of her knees 11 cm;
- how far down she looks in `turn_left` and `turn_right`. The recorded person watched the floor the whole way round;
- her head at the end of `stop`, which the recorded woman held 14° aside;
- the fingers of her left hand in `idle`, which hang loose and close a little once in every round. The right hand is as before, because it holds the brush when she paints;
- a deeper bend in `pick_up` and `put_down`, with nearly straight legs as in the recording.

**What still looks wrong**, worst first:

- The face and eyes do not move.
- In `turn_left` and `turn_right` she steps up to 0.6 m wide, as the recorded person did. That is wide for a closed wrapper. Two turns of 90° suit her better.
- `idle` and `sit` are very quiet. The livelier stretches of the recording show her reading a wristwatch and looking at her nails, so we left them out.
- `idle_look` and `sit_look` look left and then right, because the person was asked to. Play them seldom.
- Her feet stand wider at the ends of the 180° turns than in `stop`, and closer when she sits. A blend moves each foot by 2 to 5 cm.
- In `pick_up` her fingers stop 12 mm above the ground.
- From `set_off` into `walk` her left upper arm turns 18°, and from `walk` into `stop` her neck turns 11°. A short blend hides both.
