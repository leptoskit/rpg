# Hens at Home

The copper hen and the grey hen share a mesh, a skeleton and six clips.
Use the BC7 files in the desktop game. Each bird has one level (no
separate LOD meshes), 5,962 triangles, two draws and 24 joints. The bird
faces +X. In the game +Y is up.

## Play the clips

Frame numbers start at zero. Each clip has 30 keys per second. The last
key of a loop matches the first. Move the bird forward at the speed
below; moving it at any other speed while keeping the same clock will
slide the feet. When two hens appear together, start them at different
phases and playback speeds between 0.93 and 1.07 (scaling forward speed
by the same factor) so they do not move in step.

| Clip | Last key | Loop | Speed | Motion |
| --- | ---: | --- | --- | --- |
| look | 36 | yes | 0 m/s | Stand and glance to one side. |
| peck | 30 | no | 0 m/s | The beak reaches the dirt at frame 12 and rises again. |
| walk | 24 | yes | 0.38 m/s | Advance 304 mm in 0.8 s. The head holds for eight frames in each step. |
| run | 14 | yes | 1.05 m/s | Advance 490 mm in 14 frames (0.467 s). Each foot bears weight for six frames. |
| flap_up | 30 | no | approach | Follow the final approach in [steps.py](steps.py). The feet grip at frame 24. |
| settle | 36 | yes | 0 m/s | Stay on the ridge. Sink onto the feet and turn the head. |

For `flap_up` and `settle`, use the offsets in `perches.json` in coat
order, brown then grey. Each row gives east, north and up in metres
relative to Home's `roof_edge`. To place her in glTF, add east, up and
minus north to the anchor. At touchdown she faces north, a 90 degree
turn about +Y.

`flap_up` covers only the last wing beats over the eave and the grip at
frame 24; it needs the perch anchor from `perches.json` plus a route up
from the yard to that height, which the game supplies. Play `settle`
immediately after frame 30 of `flap_up`, keeping the bird locked to the
same `perches.json` offset and +90 degree turn so her toes stay on the
ridge binding.

## Build and check

Set `B` to Blender, `E` to rpg-look, `K` to the Home-03 folder and
`Z` to a fresh folder with the approved `target_hens.png`. Run from the
repository root with KTX tools, ImageMagick and FFmpeg on PATH. Save the
original [Enhanced image of feather](https://commons.wikimedia.org/wiki/File:Enhanced_image_of_feather.jpg)
by Jen-yu Wang as `feather.jpg` in `Z`. It is licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Keep its
credit in the game. The bake checks the catalogue hash, crops a patch
and keeps fine relief from the barbs.

```sh
C=art/blender/hen
timeout 210 "$B" -b --factory-startup -t 4 --python-exit-code 1 -P "$C/build.py" -- "$Z"
for coat in brown grey; do
  timeout 180 "$B" -b --factory-startup -t 4 --python-exit-code 1 -P art/gpu_textures.py -- "$Z/${coat}_hen.glb" "$Z/${coat}_hen.bc7.glb"
done
timeout 90 "$B" -b --factory-startup -t 4 --python-exit-code 1 -P "$C/check.py" -- "$Z" "$K"
timeout 420 "$B" -b --factory-startup -t 4 --python-exit-code 1 -P "$C/review.py" -- "$Z" "$K" 8
for pose in look flap_up peck; do
  timeout 120 "$E" sheet "$Z/$pose" --local-exposure on --size 900x1080 --out "$Z/$pose"
done
timeout 120 python3 "$C/sheet.py" "$Z"
timeout 1100 python3 "$C/film.py" "$E" "$Z"
(cd "$Z" && sha256sum brown_hen.glb brown_hen.bc7.glb grey_hen.glb grey_hen.bc7.glb perches.json > locked.sha256)
(cd "$Z" && sha256sum -c locked.sha256)
```

Blender projects the colour and tangent normals of 1,660 curved feathers
onto the coat. A separate atlas carries loose down, the wing tips and the
comb. The dark tail stays opaque. To reuse the maps after a shape edit,
put `--geometry-only` before `"$Z"` in the first command.

The sheet checks the mesh and motion data in all four files byte for byte.
Only the two colour maps change between the desktop coats.
The motion check reads the actions back. It measures travel at planted toes
and during each head hold, follows the tip of the beak and tests ten
sole points on the Home roof mesh. It checks the mesh against the twelve
heights in `roof_edge.json`. The test samples keyed poses. It does not
measure motion between keys or account for uneven ground elsewhere.

Read `engine_hens.png` at full size. The first column shows the drawing.
The grey crop faces the other way for comparison. Cycles reads the GLB
with PNG textures. The engine reads the BC7 copy. All three poses use
the same patch of yard so the silhouettes are easy to compare. The
half-pixel pan at 6 m checks for new bright samples in each pair of stills.

`engine_pair.png` shows both coats at 1.5 m. `engine_hens.mp4` shows the
six clips at both distances at 15 fps. Each frame comes from two engine
cameras aimed at the midpoint of the hens. `engine_contacts.png` has
one frame per clip. Use `--stills` for just the pair and the sheet.
