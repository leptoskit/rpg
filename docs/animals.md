# That goat

The rig, gaits, clips and checks here stand. Her shape, face and coat are below our [photoreal goal](art-direction.md) and are to be rebuilt on the same skeleton.

The West African dwarf doe has a wide cream belt with a dark thumbprint on her right flank. In the yard she can swivel either ear towards a voice. On the ridge only one turns towards the family.

## Build and check

Run from the repository root with Blender 5.1, ImageMagick and FFmpeg. Set `RENDER_MODEL` to the LeptosKit example executable. The roof picture uses the family home, which [the village script](../art/readme.md) builds separately.

```sh
out=out/art/goat
blender -b --factory-startup --python-exit-code 1 -P art/blender/goat.py -- "$out"
blender -b --factory-startup --python-exit-code 1 -P art/blender/goat_review.py -- "$out" --check --stills --film --roof out/art/home
"$RENDER_MODEL" "$out/village_doe_lod0.glb" "$out/pictures/engine.png" alert 0.4 --size 960x760 --distance 1.56 --aim-y 0.35 --pitch 8 --yaw -31 --fov 35
python3 art/blender/goat_sheet.py "$out"
```

`--clay` on the builder shows scale. `--reuse` keeps the maps. The three GLBs have 7,978 / 2,994 / 994 triangles, 41 joints, one material and two UV sets with the same non-overlapping layout. Each embeds the same 2048 colour, tangent normal and ORM sheets. The groom is a height bake of tapered strands in UV space. The beard and tail have solid cores and tapered locks with fine tips cut into the colour map’s alpha channel. Keep the material in mask mode. The Cycles proofs use the ear weights for local subsurface scattering. LeptosKit currently applies scattering per material, so the portable GLB keeps the dusty lining and fine hairs without that lighting effect. `goat.json` records local URLs and SHA-256 hashes. All geometry, maps and motion were made for the game.

For the optional BC7 and ASTC builds, follow [the packing steps](../.agents/skills/modelling-pipeline/SKILL.md#3-optimise) with `-kv -af 30 -ac` to preserve the second UVs, sampling rate and constant channels. Pack before making the sheet to include the files in the manifest.

Repeat the review with `--check --level 1` and `--check --level 2`. To compare a previous export on the sheet, keep its `pictures/`, `strips/` and LOD 0 GLB in a separate output directory. Run the review there with `--clay` alone to match the lighting and cameras. Then run `python3 art/blender/goat_sheet.py "$out" --sheet-only --before OLD_DIRECTORY`.

## Playback

Metres, +X forward, +Y up in glTF. Move the actor by the stated speed. Times are zero-based at 30 fps. Each clip includes a final key at its duration. Skip that duplicate on looping. Sound and dust should trigger on first contact.

| Loop | Frames | m/s | Left fore | Right fore | Left hind | Right hind | Stance frames |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| walk | 28 | 0.542143 | 7 | 21 | 0 | 14 | 17 |
| trot | 18 | 1.141667 | 0 | 9 | 9 | 0 | 8 |
| run | 16 | 2.040000 | 10 | 9 | 1 | 0 | 4 |

Stance counts intervals. For example, the right hind hoof plants at frame 0 of the run and lifts after frame 4. Both hind feet pass outside the forefeet under the belly. All four hooves clear the ground on frames 6–8.

All other clips are stationary in actor space. Switch one-shots at the named loops' first frame. The check reimports the GLB and compares every vertex at each join and a sole vertex through every stance.

| Clip | Frames | Entry → exit | Cue |
| --- | ---: | --- | --- |
| idle | 78 | loop | Breath, ear, blink |
| chew | 72 | loop | Three sideways bites and a swallow |
| graze | 117 | idle → idle | Lower to the ground and crop |
| ridge | 96 | loop | Hold breath, turn one ear at 34 |
| bleat | 39 | ridge → ridge | Call from 7 to 32 |
| brace | 67 | idle → idle | Resist a pull towards +X |
| alert | 24 | idle → watch | Ears lead, head peaks at 8 |
| watch | 54 | loop | Freeze |
| carried | 58 | loop | Align the chest to Uko's forearm |
| sneeze | 43 | carried → carried | Release at 18 |
| descend | 45 | ridge → idle | Last ledge, forefeet land at 27, hind at 31 |
| seek | 149 | idle → idle | The second look lasts longer |
| settle | 99 | idle → rest | Knees first, head last |
| rest | 106 | loop | A small breath |

`descend` covers the last 30 cm of the route. Put the lip 20 cm forward of the origin. For frames 17–27, with `t = (frame - 17) / 10`, advance by `0.76t` m and change height by `-0.30t + 0.545t(1-t)` m relative to takeoff. Hold the end positions outside that interval. The scene supplies the approach, the wall, the rope and the boy.

## Building another quadruped

[The solver](../art/blender/quadruped.py) owns joint transforms and foot targets. [The doe rig](../art/blender/goat_rig.py) owns her landmarks, weights and controls. [Her movement](../art/blender/goat_motion.py) supplies poses and bakes the keys. Keep the next animal’s proportions and acting in its own files.

1. **Measure the bind pose in millimetres.** In Blender, +X points to the nose, +Y to the animal’s left and +Z up. The mesh itself is in metres. List each spine bone as `(name, parent, start_xyz, end_xyz)` with parents first. The doe uses root → pelvis → loin → chest → neck → poll → head. The jaw carries the beard, the pelvis carries two tail joints, and the chest carries independent blades. Each eye, lid and ear attaches to the head.
2. **Lay out two limb profiles.** Each `Leg` takes a name, spine parent, half the stance width and six (x, z) pairs. In order these mark the shoulder or hip, elbow or stifle, wrist or hock, ankle, paw pivot and toe. The first three links need a slight bend in their natural directions. The last two can roll separately. Use `Rig(spine, (fore, hind))`, call `add` for each extra joint, then `build` once.
3. **Bind each detail level.** Pass `rig.bind(mesh_object, weights)` one dictionary per vertex in mesh order. Use at most four bone names and weights summing to one. `fore.bones(1)` returns the five left limb names, `fore.bones(-1)` the right. Blend upper legs into the girdle and blades into the ribs. Weight the sole to the final foot joint. The doe’s ring indices are specific to her topology.
4. **Block the gait before the face.** The following example uses the doe’s walk. Strikes are left fore, right fore, left hind and right hind. The optional `contact` pairs shift the centres of the fore and hind tracks forward and outward in millimetres. In stance the targets move back at the same speed the actor advances.

Run this in a fresh Blender scene with `art/blender` on the Python path. Replace `skeleton()` with your own rig factory once you have checked the example.

```python
import bpy
from goat_rig import skeleton
from quadruped import Gait, rotate, translation

rig = skeleton()
bpy.context.scene.render.fps = 30
rig.obj.animation_data_create().action = bpy.data.actions.new("walk")
walk = Gait(frames=28, stride=506, stance=17, rise=53, pitch=34, strikes=(7, 21, 0, 14))
for frame in range(walk.frames + 1):
    feet = walk.targets(rig.legs, frame)
    turns = {"root": translation((0, 0, -6)), "chest": rotate(y=2)}
    rig.pose(turns, feet, poles={})
    for bone in rig.obj.pose.bones:
        for channel in ("location", "rotation_quaternion"):
            bone.keyframe_insert(channel, frame=frame, group=bone.name)
```

Start each action at frame zero. Keep it with `use_fake_user` when switching actions and sample all bones on export, as in [the GLB builder](../art/blender/goat.py). Angles are in degrees. `feet[(leg.name, side)]` holds `((dx, dy, dz), pitch)` relative to bind. For extreme folds, `poles` takes the same key and an absolute `(blend, elbow_xyz, wrist_xyz)` in millimetres. A blend of one overrides both intermediate joint positions.

**For a leopard**, divide the loin between more joints and turn the pelvis and chest in opposite directions on the gather. Extend the tail chain. Increase the foreleg’s `glide` to let the scapula travel and tune `clearance` to keep folded elbows outside the ribs. Give the toes their own weights. Set `pad_flex` between zero and one to cancel that fraction of ankle pitch at the toe in swing. A compressing pad would need additional skin controls.

For a direct-register walk, start with the fore and hind pads on the same lateral track. If their centres are `D` mm apart along X after the contact offsets, the hind strike follows the same-side fore strike by `D × frames / stride` frames, modulo the cycle. Round to a frame and correct the residual distance with the hind contact offset. Check the prints with the actor moving at `stride × 0.03 / frames` m/s. Adapt the [export checks](../art/blender/goat_review.py) to the new foot names, joints, clip joins and flight times before judging the imported mesh.

## Observation only

[Seimawu Sugri Seidu's doe](https://commons.wikimedia.org/wiki/File:West_African_dwarf_goat.jpg), [Jean's pair](https://commons.wikimedia.org/wiki/File:West_African_Nigerian_dwarf_goats_%281806586469%29.jpg), [Trisha Shears' profile](https://commons.wikimedia.org/wiki/File:Nigerian_Dwarf_Goat_001.jpg) and [ArizonaLincoln's photograph](https://commons.wikimedia.org/wiki/File:Nigerdwarfgoat.jpg) informed the proportions and markings.

For movement see [goats crossing rocks](https://commons.wikimedia.org/wiki/File:Goats_video.webm), [the planted forefoot at Mortka](https://commons.wikimedia.org/wiki/File:Afrikanische_Zwergziege_in_Mortka_%285%29.webm), [walking at Hoyerswerda](https://commons.wikimedia.org/wiki/File:Afrikanische_Zwergziegen_%28Zoo_Hoyerswerda%29_%282%29.webm), [opposing a push](https://commons.wikimedia.org/wiki/File:Fight_between_goats.jpg) and [the uphill hock](https://commons.wikimedia.org/wiki/File:Markhor_Goats_Climbing_%286252152522%29.jpg).

The [Goat Milk Stuff kids](https://www.youtube.com/watch?v=ABtVHVqPfmc) show the short stride of Nigerian dwarfs. Compare the [side view in slow motion](https://tenor.com/view/jumping-goats-slower-jumping-happy-excited-goat-gif-6215518650969081905) with [Country Living’s head-on run](https://tenor.com/view/goat-running-free-herd-field-gif-12764156) for the gather, suspension and forefoot catch. No images, recordings or motion data from these sources are in the assets.
