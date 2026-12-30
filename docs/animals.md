# That goat

The West African dwarf doe has a wide cream belt with a dark, oblique thumbprint on her right flank. In the yard she can swivel either ear towards a voice. On the ridge she looks down at the player, then turns just one ear. Compare her with `target_goat_roof.png` and `target_goat_portrait.png`. Use Quest 2’s low western sun and open shade. The [Home ridge](../art/blender/home_real/README.md) sets the footing.

## Build and check

Run from the repository root with Blender 5.1, ImageMagick, KTX-Software and gltfpack. Set `home` to the Home export containing its original Blender-readable GLB, sky and ridge strip.

```sh
out=out/art/goat-real/shipping
home=out/art/home-real/home-01
goat_blender() {
  timeout 360 blender -b -t 4 --factory-startup --python-exit-code 1 -P "$@"
}
goat_blender art/blender/goat.py -- "$out" --model
for level in 0 1 2 3; do
  goat_blender art/blender/goat_review.py -- "$out" --check --level "$level" --ridge-strip "$home/roof_edge.glb"
  model="$out/village_doe_lod$level"
  for format in bc7 astc; do
    goat_blender art/gpu_textures.py -- "$model.glb" "$model.$format.ktx.glb" --target "$format"
    timeout 90 gltfpack -i "$model.$format.ktx.glb" -o "$model.$format.glb" -c -kn -km -kv -af 30 -ac -vp 16
  done
done
goat_blender art/blender/goat_review.py -- "$out" --roof "$home" --look "$home/shared"
for view in roof yard; do
  timeout 90 rpg-look shot "$out/roof" --camera "$view" --local-exposure off --size 790x516 --out "$out/roof/engine_$view.png"
done
python3 art/blender/goat_sheet.py "$out" --manifest-only
```

Each level has 42 joints, the same 22 clips and two UV sets. The table gives the dimensions of the square textures after packing. The three pelt maps are base colour, tangent normal and occlusion/roughness/metallic. The last column counts the separate quads for longer hairs.

| Level | Triangles | Draws | Pelt | Guard hair mask | Quads |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 44,144 | 4 | 2048 | 512 | 7,280 |
| 1 | 14,416 | 4 | 1024 | 256 | 1,900 |
| 2 | 4,904 | 4 | 512 | 128 | 380 |
| 3 | 1,424 | 3 | 512 | — | 0 |

The [undercoat](../art/blender/goat_strands.py) follows the growth direction on each patch. The bake samples the curved hairs at twice map resolution and takes the upper surface at crossings. [Longer hairs](../art/blender/goat_fibres.py) pick up the colour and weights at their roots. Keep their vertex colour, mask mode and all sixteen coverage regions through mip generation. The beard follows the jaw. The two eye bones counter-roll as she lowers her head. Each lid closes around the same centre as its globe.

Use the original GLBs for Blender, `.bc7.glb` on desktop and `.astc.glb` on devices that support ASTC. The intermediate `.ktx.glb` files keep uncompressed geometry. `goat.json` records relative URLs, author, licence, lengths and SHA-256 hashes. All geometry, maps and motion were made for the game.

The checks reimport each original GLB, inspect its weights, compare every vertex at each clip join and track a sole vertex through each stance. At level 0 they also measure the closest point on both lids during the blink. The separate ridge check casts down from each hoof onto the actual roof in `ridge`, `bleat` and `roof_brace`. It checks the stationary encounter at `roof_edge`. The scene still needs to follow the timber along the approach and turn at `roof_corner`.

### Optional pictures and motion sheet

Run the builder with `--clay` to check scale or `--strands` in a separate output folder to see the full undercoat in Cycles. Omit `--model` to render the four levels. Use `--reuse` after geometry edits that preserve the UV layout. For the review sheet, run `goat_review.py` with `--stills --film` and the same output folder. This adds Cycles close-ups and an Eevee motion reel. Add the game view as `pictures/engine.png` before running `python3 art/blender/goat_sheet.py "$out"` with FFmpeg and its drawtext filter available. Use `--sheet-only --before OLD_DIRECTORY` to compare with a previous review folder containing matching clay pictures and a run strip.

## Playback

Metres, +X forward, +Y up in glTF. Move the actor by the stated speed. Times are zero-based at 30 fps. Each clip includes a final key at its duration. Skip that duplicate on looping. Sound and dust should trigger on first contact.

| Loop | Frames | m/s | Left fore | Right fore | Left hind | Right hind | Stance frames |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| walk | 28 | 0.552632 | 9 | 23 | 0 | 14 | 17 |
| trot, trot_chew | 18 | 1.141667 | 0 | 9 | 9 | 0 | 8 |
| roof_walk | 30 | 0.383000 | 5 | 20 | 0 | 15 | 19 |
| roof_trot | 18 | 0.861667 | 0 | 9 | 9 | 0 | 9 |
| run | 16 | 2.040000 | 10 | 9 | 1 | 0 | 4 |

Stance counts intervals. For example, the right hind hoof plants at frame 0 of the run and lifts after frame 4. Both hind feet pass outside the forefeet under the belly. All four hooves clear the ground on frames 6–8.

Switch one-shots at the named loops’ first frame. Attach the half-eaten leaf boat to `leaf` under `jaw` with the identity transform. At bind, the socket has model axes and sits at `(0.508, 0.481, 0)` m in glTF. Use `trot_chew` for the moving bite.

At `roof_edge` face south, turning −90° around glTF up. Place the actor at `(-0.017, -0.064, 0)` m relative to the strip origin, or `(-6.017, 5.736, -0.6)` m in Home. The right feet roll 17° onto the sloped side of the pole. The left pair stand on top.

| Clip | Frames | Entry → exit | Cue |
| --- | ---: | --- | --- |
| idle | 78 | loop | Breath, ear, blink |
| chew | 72 | loop | Three sideways bites and a swallow |
| graze | 117 | idle → idle | Lower to the ground and crop |
| climb | 42 | idle → ridge | Forefeet land at 24, hind at 31 |
| ridge | 96 | loop | Look down, turn one ear at 34, hold the look through 63 |
| roof_brace | 67 | ridge → ridge | Resist the rope with feet on the pole |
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

The clips are in place. The scene supplies travel between levels. `climb` covers a single 30 cm rise. For frames 15–24, with `t = (frame - 15) / 9`, advance by `0.76t` m and rise by `0.30t + 0.441t(1-t)` m. Hold the end positions outside that interval.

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
walk = Gait(frames=28, stride=350 * 28 / 19, stance=17, rise=53, pitch=34, strikes=(9, 23, 0, 14))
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
