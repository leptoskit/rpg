# That goat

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

`--clay` on the builder shows scale. `--reuse` keeps the maps. The three GLBs have 5,986 / 2,904 / 958 triangles, 39 joints, one material and two UV sets with the same non-overlapping layout. Each embeds the same 2048 colour, tangent normal and ORM sheets. The groom is a height bake of tapered strands in UV space. Short solid locks keep the beard and tail legible in the opaque shadow pass. `goat.json` records local URLs and SHA-256 hashes. All geometry, maps and motion were made for the game. For the optional BC7 and ASTC builds, follow [the packing steps](../.agents/skills/modelling-pipeline/SKILL.md#3-optimise) with `-kv -af 30 -ac` to preserve the second UVs, sampling rate and constant channels. Pack before making the sheet to include the files in the manifest.

## Playback

Metres, +X forward, +Y up in glTF. Move the actor by the stated speed. Times are zero-based at 30 fps. Each clip includes a final key at its duration. Skip that duplicate on looping. Sound and dust should trigger on first contact.

| Loop | Frames | m/s | Left fore | Right fore | Left hind | Right hind | Stance frames |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| walk | 28 | 0.542143 | 7 | 21 | 0 | 14 | 17 |
| trot | 18 | 1.141667 | 0 | 9 | 9 | 0 | 8 |
| run | 16 | 2.040000 | 8 | 6 | 2 | 0 | 5 |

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
| carried | 58 | loop | Parent the chest to Uko's arms |
| sneeze | 43 | carried → carried | Release at 18 |
| descend | 45 | ridge → idle | Last ledge, forefeet land at 27, hind at 31 |
| seek | 149 | idle → idle | The second look lasts longer |
| settle | 99 | idle → rest | Knees first, head last |
| rest | 106 | loop | A small breath |

`descend` covers the last 30 cm of the route. Put the lip 20 cm forward of the origin. For frames 17–27, with `t = (frame - 17) / 10`, advance by `0.76t` m and change height by `-0.30t + 0.545t(1-t)` m relative to takeoff. Hold the end positions outside that interval. The scene supplies the approach, the wall, the rope and the boy.

## Another quadruped

[The rig](../art/blender/quadruped.py) takes a parented spine and two leg profiles in millimetres, Z up. Supply six landmarks per leg from the shoulder or hip through elbow or stifle, wrist or hock, fetlock, foot and toe. Keep some bend in the bind pose. The solver preserves the relative bends and moves the shoulder or hip at full extension. Each gait supplies stride, stance, lift, toe pitch and four strike offsets. Override elbow and knee targets for a deep fold.

[The doe](../art/blender/goat_rig.py) adds the neck, poll, head, independent ears, eyes, upper and lower lids, jaw, beard and two tail joints. For a leopard, add lumbar and tail joints, increase foreleg `glide`, set `clearance` for the width of the chest, raise `pad_flex` above zero so the toes can uncurl separately from the ankle, and retime the hind paw to follow the forepaw's print. Give the gallop a much larger spine excursion.

## Observation only

[Seimawu Sugri Seidu's doe](https://commons.wikimedia.org/wiki/File:West_African_dwarf_goat.jpg), [Jean's pair](https://commons.wikimedia.org/wiki/File:West_African_Nigerian_dwarf_goats_%281806586469%29.jpg), [Trisha Shears' profile](https://commons.wikimedia.org/wiki/File:Nigerian_Dwarf_Goat_001.jpg) and [ArizonaLincoln's photograph](https://commons.wikimedia.org/wiki/File:Nigerdwarfgoat.jpg) informed the proportions and markings. For movement see [goats crossing rocks](https://commons.wikimedia.org/wiki/File:Goats_video.webm), [the planted forefoot at Mortka](https://commons.wikimedia.org/wiki/File:Afrikanische_Zwergziege_in_Mortka_%285%29.webm), [walking at Hoyerswerda](https://commons.wikimedia.org/wiki/File:Afrikanische_Zwergziegen_%28Zoo_Hoyerswerda%29_%282%29.webm), [opposing a push](https://commons.wikimedia.org/wiki/File:Fight_between_goats.jpg) and [the uphill hock](https://commons.wikimedia.org/wiki/File:Markhor_Goats_Climbing_%286252152522%29.jpg). No images, recordings or motion data from these sources are in the assets.
