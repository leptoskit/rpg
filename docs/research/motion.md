# Realistic movement

Read and tested on 29 December 2026. **Measured** means we ran it, **computed** means arithmetic, and **ours** is our judgement. The rest is from the link beside it.

## Recommendation

1. **Runtime: short clips, inertial blending, and corrections on top** for feet, hands, eyes, breath and hits. Label foot contacts in every clip now, so motion matching can come later without redoing the data.
2. **Data: [RoboMoCap](https://huggingface.co/datasets/BitRobot/robomocap) for adults and [Kinder-Gator](https://zenodo.org/records/4079507) for the child**, both CC BY 4.0. The owner films what they lack, and [GEM-X](https://github.com/NVlabs/GEM-X) turns it into motion.
3. **Skeleton: one for everyone, with 64 bones.** Keep the Quaternius names and axes, drop the 16 cloth bones, add 8 twist bones. A clip may contain no other bone.

## The proof

Two RoboMoCap takes on MakeHuman's CC0 body, retargeted in Blender: stand, start, walk, stop and turn; then carry a basket, squat and set it down. Slide is how far the skin of a planted sole moves, read back from the exported GLB. **Measured.**

| Clip | Copied: median / worst | Cleaned: median / worst | Deepest sole under the floor |
| --- | --- | --- | --- |
| Walk, adult | 8.9 / 54.3 mm | **0.6 / 6.2 mm** | 39 → 1.5 mm |
| Set down a basket | 9.6 / 82.5 mm | **0.4 / 3.9 mm** | 24 → 4.3 mm |
| Same walk, age eight | 5.4 / 34.4 mm | **0.5 / 4.9 mm** | 23 → 0.2 mm |

The same foot markers decide when to pin a foot and when to measure it, so low numbers are partly by design. An export from just before the last knee fix also loaded in LeptosKit's `render_model` and posed correctly at four moments. Films, models and scripts are in the project's `out/art/motion-study` folder, outside Git.

**The raw data had faults.** Its floor sloped 12–22 mm per metre. Its skeleton stood with knees bent 13–21° while the performer's video shows straight legs. Some other takes have a forearm turned the wrong way. Watch the source video beside every clip.

**What still looks wrong:**

- **He is not alive.** Eyes, face and fingers never move, and he does not breathe. He turns and squats without looking first.
- **The basket looks light.** He stays upright, and his fingers press on it instead of gripping.
- **His elbows stick out in the squat**, because our arms are longer than the performer's and the hands are locked.
- **One knee stays about 20° bent** when he stands, and his hips sit a little too far back.
- **He walks as if in shoes**, because the performer wore them, and his toes stay curled a moment too long.

## What to build, in order of what it buys

The order is **ours**.

1. **Feet that stay put, with bending toes.** *The Last of Us Part II* corrects feet all the time and pins a foot once it slows ([slides](https://gdcvault.com/play/1027118/Motion-Matching-in-The-Last)).
2. **Real starts, stops and turns, chosen by which foot is down.** *Red Dead Redemption 2* needed this for its horses, because the foot cycle decides whether a change works ([report](https://www.pcgamer.com/the-mind-boggling-work-that-went-into-red-dead-2s-incredibly-lifelike-horses/)).
3. **Weight.** Slow before a corner. Capture loads as loads, since they change the whole walk.
4. **Hands that hold.** Copied palms wandered up to 110 mm on our basket. Locked, they do not move.
5. **Signs of life.** Eyes lead, then head, then body. Everyone breathes, and no two people move in step (**ours**).
6. **Hits.** *God of War* snaps the target into a strong pose, holds both fighters for an instant, then follows through ([article](https://blog.playstation.com/2022/10/04/game-developers-explain-what-makes-god-of-war-2018s-combat-tick/)).
7. **Cloth, then ragdolls**, as the [graphics research](graphics.md) says.

## The runtime

| | Clips, inertial blending, corrections | Motion matching | Learned motion matching |
| --- | --- | --- | --- |
| Data | About 12 minutes to start (**ours**) | *Part II*: 2 h 17 min for the player, 6 h 34 min for everyone else | The same, and 15–29 hours of training |
| Memory | **3 MB** (**computed**: 22 joints, 30 Hz, 6 bytes each) | About 98 MB for that second set, at the same sizes. Naughty Dog: "rather memory hungry" | [5–11 MB](https://theorangeduck.com/media/uploads/other_stuff/Learned_Motion_Matching.pdf), against 12–137 MB unlearned |
| CPU per person | About 32 µs while changing clip, [on an Xbox One](https://history.siggraph.org/wp-content/uploads/2022/09/2017-Talks-Bollo_High-Performance-Animation-in-Gears-of-War-4.pdf). Corrections are extra | A search every few frames | 100–130 µs, plus 200 µs every tenth frame |
| Verdict | **Chosen.** Small, and one bad clip is easy to fix | More variety, from data we do not have | Hard to correct by hand |

A blend tree with inertial blending is the first column without corrections. Phones have [40 MB for meshes and animation together](graphics.md). Move to motion matching when the hand-made changes get hard to manage. **The simulation keeps control of position.** The clip follows the distance it has moved, and the body may drift a few centimetres ([how](https://theorangeduck.com/page/code-vs-data-driven-displacement)). To keep weight, the simulation takes its starting and stopping speeds from the clips.

**Engine steps, each one visible.** The 3D layer already crossfades up to four clips. The game layer cannot reach that, and nothing calls the blending and IK in `anim_ik.rs`.

1. Stand and walk in the game layer over a grid, with foot slide in millimetres on screen.
2. Inertial blending. Mash start and stop: no pop.
3. Contact labels, pinned feet, toes, lowered hips, twist bones. The number falls. Then stand him on a slope.
4. Movement by distance, with starts, stops and turns chosen by foot. He stops on a mark.
5. Layers with bone masks, then hands, gaze and breath. He walks with a load, looks at a basket and takes it.
6. Two people on one shared point: a parcel, then a hug.
7. Hits: a pose, a pause for those two only, and a push along the bones.
8. Compressed clips. Then measure 24 people on desktop and 8 on a phone, aiming for 1.5 ms (**ours**).

## The skeleton

One 64-bone skeleton carried the same clip on the adult and the eight-year-old. RoboMoCap's 23 joints map onto it, GEM-X's 77 should, and the free Quaternius clips keep the names they need.

- **Clip bones:** no clip may contain a bone outside these 64. Clips store 53 of them: 23 for the body and 30 for the fingers.
- **Helpers:** the other 11 are 8 twist bones, the jaw and two eyes. The engine or the face drives them on top of the clip, so clips do not store them. **Our test exports still do, so strip them before a clip ships.** A person seen close may have more helpers, such as a second forearm twist or corrective joints. Lower levels of detail drop them. The [people budgets](people.md#budgets) give the numbers.
- **Twist bones:** one in each upper arm, forearm, thigh and calf, worked out after IK.
- **Why:** turn a wrist 90° and skin on a single forearm bone thins to 71% of its width. One twist bone keeps 92%, two keep 97% (**computed**). Give people seen close a second in the forearm.
- **Adult and child** share names, axes and clips, not bone lengths. An adult's walk on him must play about 1.25 times faster, and he still reads as a small adult. Use children's takes for his walk, run and play.
- **The real bodies:** [people.md](people.md) picks [MHR](https://github.com/facebookresearch/MHR), which has its own 127 joints. Bind it to these bones instead. Its extra twist joints become helpers.

## Motion data we may ship

| Source | Licence and date | What it has |
| --- | --- | --- |
| **RoboMoCap** | CC BY 4.0, card of 8 Dec 2026 | 197 hours of adults in shoes. Starts, stops, turns; loads on head, shoulder and hip; water; sitting on the floor; handovers; carrying together; stumbles; punches. No children, hugs, weapons or fingers |
| **Kinder-Gator 2.0** | CC BY 4.0, 11 Oct 2020 | Eight children of 5–10 and nine adults. Walk, run, jump, throw, punch, kick |
| **[Notre Dame, non-cyclic activities](https://doi.org/10.7274/28689221.v1)** | CC BY 4.0, 2025 | Ten adults, 57 markers at 200 Hz. Sit down, get up, pick up, tie a shoe, squat, look behind, turn, foot on a chair |
| **[Ohio State, Open Motion Data](https://accad.osu.edu/research/motion-lab/system-data)** | CC BY 3.0 | Three adults. Crouch, lift a box, carry it while they walk or run, turns of 45°, 90° and 135°, wait, sway |
| **[Cornell, bimanual handovers](https://doi.org/10.5281/zenodo.7767535)** | CC BY 4.0, 2023 | Pairs of adults who give and take with one or two hands. Upper bodies only |
| **[100STYLE](https://zenodo.org/records/8127870)** | CC BY 4.0, 4 May 2022 | One actor walking 100 ways, old age included |
| Quaternius, Mesh2Motion | CC0, in the [asset survey](assets.md#everyday-animation) | Stylised. Blocking out, and some weapons |

CC BY lets nobody add a rule against extraction (§2(a)(5)), has no share-alike, and asks for credit and a note of changes (§3(a)). From RoboMoCap use only the BVH and marker files: `smplx.npz` and `hands_mano.npz` bring in SMPL. Strip its metadata, which names performers. **Credit:** "RoboMoCap" by Deshmukh, Tung, Li, Bhardwaj, Adeniji, Liu, Cho and Duan, [arXiv 2611.10994](https://arxiv.org/abs/2611.10994), CC BY 4.0, changed.

[CMU](https://web.archive.org/web/20250119001310/http://mocap.cs.cmu.edu/faqs.php) may be "copied, modified, or redistributed without permission" (archived 19 Jan 2025), but is old and noisy. **Still missing:** barefoot walking, pounding, mending nets, paddling and hugs, which the owner can film; and spears, machetes and guns, which start from the CC0 clips. **Animals:** nothing better than the [goat's method](../animals.md), keyed by hand from reference.

**Rejected:**

| Source | Why |
| --- | --- |
| LAFAN1; Bandai Namco; InterHuman (two people) | CC BY-NC-ND 4.0; CC BY-NC 4.0; CC BY-NC-SA 4.0. Non-commercial, §2(a)(1) |
| [AMASS](https://amass.is.tue.mpg.de/license.html), [SMPL](https://smpl.is.tue.mpg.de/modellicense.html), Motorica Dance | Commercial use prohibited, or only with written consent. No date shown |
| [BONES-SEED](https://bones.studio/info/seed-license) | 142,000 clips, but §7 keeps raw data confidential and the licence ends above $1M revenue |
| [Mixamo](https://web.archive.org/web/20260105134624/https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html), [MoCap Online](https://web.archive.org/web/20260825011830/https://mocaponline.com/pages/standard-license), [Fab](https://www.fab.com/eula) | Allowed in games, but not as files others can take, and a web build hands them over. MoCap Online §1.1 says so outright. Archived 5 Jan and 25 Aug 2026; Fab undated |

## Motion from video, and generated motion

| Tool | Licence | Verdict |
| --- | --- | --- |
| **GEM-X**, 30 Oct 2026 | Code Apache-2.0, weights [NVIDIA Open Model License](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/) of 24 Oct 2025: commercial, no claim on output. No SMPL | **Use.** Body, hands and path from one camera. Needs an NVIDIA GPU, and a free account for hand weights |
| [SAM 3D Body](https://github.com/facebookresearch/sam-3d-body) | SAM License, 19 Nov 2025: commercial, but not for weapons work | Spare. One frame at a time, so it needs smoothing |
| [GVHMR](https://github.com/zju3dv/GVHMR), [WHAM](https://github.com/yohanshin/WHAM) | Both need SMPL. GVHMR also excludes entertainment | **No** |
| **Rokoko Vision** | [Terms](https://www.rokoko.com/terms-of-use), 16 Jul 2026. §3.1: no claim on your content. §3.4: may share it, made anonymous, to improve products | **Paid fallback.** $10–12 a month for 10 minutes |
| DeepMotion | [Terms](https://www.deepmotion.com/terms-of-use), 30 Mar 2025: they own the output, and players must not be able to extract it | **No** |
| **[Kimodo](https://github.com/nv-tlabs/kimodo)**, 15 Oct 2026 | As GEM-X. Avoid its SMPL-X version | Offline, to fill gaps between our poses. About 17 GB of GPU memory, and a free account |

None of these was run. Learned controllers and active ragdolls must wait. [ARDY](https://github.com/nv-tlabs/ardy), NVIDIA's live version of Kimodo, needs about 14 GB for its text model alone, and the engine's physics has no joints. Move One costs [$18–490 a month](https://docs.move.ai/knowledge/move-one-pricing); we could not open its licence.

### Whose video

- **Study by eye: anything** you can lawfully watch. Note the timing, then act it out or key it.
- **Capture only from** video we filmed, or video with written permission from its owner and everyone in it.
- **Never capture from** YouTube, films, sport or other games. [YouTube's terms](https://www.youtube.com/static?template=terms) (17 Mar 2025) forbid it without permission. In the US ordinary movement is not protected ([Circular 52](https://www.copyright.gov/circs/circ52.pdf)), but short choreography can be ([*Hanagami v. Epic*](https://law.justia.com/cases/federal/appellate-courts/ca9/22-55890/22-55890-2023-11-01.html), 2023).
- **Film adults only**, each with a signed release for capture, changes and sale in a game. None of this is legal advice.

### Filming sheet for the owner

**Set up.** Daylight, firm flat ground, plain background. Phone on a tripod at hip height, 4–5 m away, sideways, 1× lens, 60 frames a second, focus and exposure locked. A second phone at a right angle. Bare feet, fitted shorts and top. Tape a line and a one-metre square on the ground. Write down your height.

**Every take.** Whole body in frame. Stand still 2 seconds, arms out 2 seconds, clap, act, stand still 2 seconds. Three times. Use a real weight, one you can lift safely.

1. **Walk:** slow, normal, hurried. Start on each foot, stop, turn left, right and right round.
2. **Load on the head:** a basin with 5–10 kg. Lift, walk, turn, stop, set down.
3. **Pound:** waist-high mortar, heavy pole. Ten strokes, change hands, rest.
4. **Sit, rise, mend a net** from the ground and a stool, second phone close on the hands. **Paddle** on a low box, both sides.
5. **React:** called from behind, startled, out of breath.
6. **Two people:** pass a parcel, a hand on a shoulder, a hug. Side-on, with a gap before and after touching.
7. **Fight, slowly:** a broom handle and a short stick. No blades, no contact.

### Moves that no free recording has

As of 30 December 2026. Until someone is filmed, these are made by hand or left out. Set up as above.

| Move | Now | How to film it |
| --- | --- | --- |
| Roll forward, roll to the side | none | On a mat, from the guard and back into it. Three each, camera sideways, second phone from the front |
| Fall backward, fall to the side | none | On a thick mat, with someone who has learned to fall. Start from the guard, lie still 2 seconds |
| Hit: light, heavy | our jolt on recorded steps | A partner pushes a pad against chest, shoulder and belly, first gently, then so that a step is needed. No blow to the head |
| Draw a bow | none | A real light bow, or a stick and a rubber band. Draw, hold 2 seconds, let go forward and never empty. Second phone from behind |
| Throw a spear | a ball is thrown | A broom handle into an empty field, standing, then with three steps |
| Load on the head | our path for the basket on recorded walks | Sheet above, number 2 |
| Basket on the hip | none | A basket with 5 kg. Walk 6 m, stop, change sides |
| Turn 45° and 90° on the spot | our steps | Stand 2 seconds, turn to a mark on the wall, stand 2 seconds. Both ways |
| Set something down with one hand, walking up to it | none | A fruit, on the ground and on a stool |
| Throw low and sideways | none | A flat stone along the ground, as over water |
| A woman sits, gets up, hands something over | from people the set does not describe, or a man | Number 4, with a woman |
| Kneel on both knees, sit back on the heels, get up | our legs under a recorded trunk | From standing, both knees at once and then one after the other. Touch the ground, lift something with both hands. Camera sideways |
| Children: sit, crouch, scratch | from grown-ups | We film adults only. A small adult, then our own changes |
| Push, hand flat on a wall, cupped carry, pull a rope, step up | only in RoboMoCap, unused until its people's consent is clear | A door or a tree, a wall, both hands full of beans, a rope tied to a sack, a step of 30 cm |

## Not verified

- We read slides, papers and articles, and watched no talk. We found no Rockstar source on GTA VI's movement.
- The terms of ActorCore, Truebones and Move One. RoboMoCap's paper does not describe performers' consent: ask the authors before shipping.
- Speed in a browser or on a phone, and movement on slopes, on stairs or in loose clothes.
