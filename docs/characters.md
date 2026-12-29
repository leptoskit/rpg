# Characters

The boy is the first person made for this game. Everyone after him uses his skeleton, his face shape names and his way of wearing cloth, so that one clip plays on all of them. This page is that standard. The look is in the [art direction](art-direction.md), and who he is in the [cast](story/cast.md).

He is built from nothing by scripts, inside Blender 5.1.1:

```bash
python3 art/fetch.py out/sources   # Python 3.11 or later; checks each file's SHA-256

/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 \
    --python art/blender/boy.py -- out/sources out/boy --check
```

This takes one to two minutes and writes `boy.glb` (the first level of detail), `boy_lods.glb` (all four), six textures and `boy.json` with the counts.

## Budget

| | Limit | The boy |
| --- | --- | --- |
| Triangles | 18,000, then 9,000, 4,500 and 2,000 | 17,938, 8,980, 4,480 and 1,980 |
| Materials | 2 | 2: `boy_head`, `boy_body` |
| Textures | Head 1K, body 2K | The same: colour, normal, and occlusion-roughness in one |
| Bones | 75 | 72 |
| Bones on one vertex | 4 | 4 |
| UV sets | 2 | The second covers the whole person once, for mud, wet and dust |

Suggested distances for the four levels: up to 6 m, 14 m, 30 m, and beyond. The third and fourth have no teeth, tongue, lashes or face shapes. The engine does not choose between levels yet.

## The skeleton

Names, axes and hierarchy are those of Quaternius's Universal Animation Library, so its clips play without retargeting: copy each bone's own rotation, and scale the pelvis's movement by leg length (`clips.Motion.borrow`). We add a jaw, two eyes and sixteen bones for the wrap, and leave out that library's leaf bones, which carry no skin.

- **Space:** metres, Y up, facing +Z, his left is +X. Origin between the feet, on the ground.
- **Along the bone is +Y.** Turning about **+X** bends a limb the way a body bends: elbows and fingers close, knees fold, the jaw drops, the eyes look down.
- **Rest pose:** arms out and down, palms facing the thighs, fingers slightly curled, feet flat and under the hips, mouth and eyes in their neutral state. It is not a T-pose. Clips store each bone's rotation inside its parent, so the rest pose does not change them.
- **Bone lengths belong to the character.** Only `pelvis` and the cloth bones have translation tracks.

| Bones | Parent |
| --- | --- |
| `root` | none; it stays on the ground |
| `pelvis` | `root` |
| `spine_01`, `spine_02`, `spine_03`, `neck_01`, `Head` | each on the one before, from `pelvis` |
| `jaw`, `eye_l`, `eye_r` | `Head` |
| `clavicle_l`, `upperarm_l`, `lowerarm_l`, `hand_l` | each on the one before, from `spine_03` |
| `thumb_01_l` to `thumb_03_l`, and the same for `index`, `middle`, `ring`, `pinky` | each on the one before, from `hand_l` |
| `thigh_l`, `calf_l`, `foot_l`, `ball_l` | each on the one before, from `pelvis` |
| `cloth_f_01`, `cloth_b_01` | `pelvis` |
| `cloth_fl_01`, `cloth_l_01`, `cloth_bl_01` | `thigh_l` |
| `cloth_fr_01`, `cloth_r_01`, `cloth_br_01` | `thigh_r` |
| `cloth_*_02` | the `_01` of the same strip |

Every `_l` has an `_r`. The capital in `Head` is the library's. The exact axes are `AXES` in [skeleton.py](../art/blender/skeleton.py), and `skeleton.NAMES` is the order.

A forearm turns with its hand: `Motion.pronate` gives it a little over half of the twist, and wrist weights are spread over several centimetres. Without both, the wrist folds like a wrung cloth.

## Face shapes

There are 24, on the head mesh, in this order. The names are in the GLB as `targetNames`.

`blink_l`, `blink_r`, `brows_up`, `brows_down`, `smile`, `grin`, `frown`, `worry`, `surprise`, `jaw_open`, then speech: `say_pp`, `say_ff`, `say_th`, `say_dd`, `say_kk`, `say_ch`, `say_ss`, `say_nn`, `say_rr`, `say_aa`, `say_e`, `say_i`, `say_o`, `say_u`.

- **`smile` keeps the lips closed.** The cheeks and lower lids carry it. **`grin` is the big one**, with all his teeth. Mix them, but do not add both at full strength.
- **The `jaw` bone and `jaw_open` do the same thing.** Use the bone in body clips and the shape in speech, never both at once.
- Speech uses the Oculus viseme set, so most lip-sync tools can drive it.
- The clip `faces` shows each shape for one second, in order. It is for checking, not for play.

## Clothes

**Nobody has a body under their clothes.** `person.py` throws away the skin between waist and hem before anything else happens, and the wrap closes itself inside. Keep it so, above all for children. A child is never rendered without clothes, and has no wounds, blood or scars, in the texture or anywhere else.

A wrap is made in three steps, and each has its own file.

1. **Shape, [wrap.py](../art/blender/wrap.py).** `wrap.drape` measures the body from waist to hem and takes one long cloth round it, with an overlap, a rolled waist and a knot. The cloth hangs straight from the widest point of the hips. Folds start at the knot. Its texture space is the cloth's own, in metres, so stripes stay straight on the cloth and bend with it.
2. **Weights, `person.hang` and `drape.weights`.** The wrap is divided into eight strips, named from the front round to his left: `f`, `fl`, `l`, `bl`, `b`, `br`, `r`, `fr`. Each strip has two bones, one above the other. A point takes from the two nearest strips. The waistband goes with `pelvis` and `spine_01`.
3. **Movement, [drape.py](../art/blender/drape.py).** End every clip with `drape.hang(motion)`. It simulates a small cloth of 32 by 9 points over capsules for the thighs, shins, seat and belly. Then it lays the sixteen bones along the cloth and stores their rotation and translation. The game only plays the result, so cloth costs nothing extra while it runs.

`hang` takes two options, for poses with the knees wide:

| Option | What it does | The boy's squat |
| --- | --- | --- |
| `give` | How many times wider the hem may get as the overlap opens | 1.6 |
| `tuck` | How firmly the front of the hem is held down between the shins, 0 to 1 | 0.3 |

**A squat or a wide seat always needs `tuck`.** Without it the cloth rises over the knees and leaves an open view underneath. Look at every such pose from the front, low down.

For the next garment:

- **A longer wrap** needs only a lower hem from `waist_and_hem`. Below the knee, look for the hem catching between the calves.
- **A heavier body** needs thicker capsules in `drape.limbs`. They were fitted to the boy and grow only with leg length. They are right when `drape.ring` lies on the modelled cloth.
- **A cloth tied at the chest, a shoulder cloth or trousers** is not solved yet. The bones hang from the hips. There are three spare bones.
- **`--check`** counts leg points outside the wrap in every clip. Expect 0 to 3, and more in a squat, where the knees really are bare.

## Clips

| Clip | Length | Speed over the ground |
| --- | --- | --- |
| `idle` | 10 s | 0 |
| `walk` | 1.64 s, two strides | 1.05 m/s |
| `tiptoe` | 2.6 s, one stride | 0.20 m/s |
| `run` | 1.16 s, two strides | 2.62 m/s |
| `crouch` | 4 s | 0 |
| `carry` | 2.1 s, two strides | 0.59 m/s |

All of them loop and play on the spot. The speed is stored in the GLB, on each clip, as `extras.metres_per_second`. If the game moves him at another speed, scale the clip's rate by the same amount, or his feet slide.

They are written as curves in [moves.py](../art/blender/moves.py), not adapted from a library. Quaternius's clips do play on him, but they make him look like a small adult hero. A child takes short quick steps, sways more, lifts the knees and never holds still. They are first versions.

## Making the next person

1. Copy `boy.py`. It is the only file about him; the rest is shared. Change `NAME` and `TONE`.
2. **`TARGETS` and `BOTH`** mix the base body: age, build and face. **`MOVES`** are soft pushes in centimetres for what the targets cannot do. **`HEADS_TALL`** sets the size of the head: 5.5 for him, more for an adult.
3. **`skin`** paints them. The shared parts are in `paint.py`: skin, palms and soles, eyebrows, cropped hair, dust. Keep palms, soles and nails lighter. Roughness gives dark skin its shape, so look at it before colour.
4. **`waist_and_hem`, `KNOT` and the cloth painter** dress them.
5. Build with `--draft`, and look at the face first: `street.py` takes pictures in village light, `sheet.py` makes the full sheet.
6. Give them their own way of moving. Timing, step length and sway tell people apart at a distance before faces do.

Points in `MOVES` and in the painters are **canonical**: centimetres on the untouched base mesh, his left positive. They keep their meaning however the body is changed.

Hair is painted and slightly raised, which works only when it is cropped. Braids, wraps and beards need their own meshes.

**Staging:** do not put a face in front of a shaded red earth wall. Skin and wall come within a few points of each other in brightness and hue. Pale sky, thatch, green or a sunlit wall all work.

## Where he comes from

The base mesh, body targets and starting skin weights are MakeHuman's, and the face shapes start from its Faceunits 01 and Visemes 02 packs. All are CC0. The links, authors and hashes are in [art/sources.toml](../art/sources.toml).

MakeHuman's Blender add-on, MPFB, is GPL. We read only its CC0 data files, with our own code. Do not install the add-on for this, and do not copy its code.
