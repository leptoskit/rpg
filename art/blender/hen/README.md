# Brown hen study

One bird in the Home yard. The head turns in `look`. The feet stay down
through one beat of `flap`. The roof, landing and other clips come later.

Set `B` to Blender, `E` to rpg-look, `K` to the sealed Home-03 folder and
`Z` to a new folder with the approved `target_hens.png`. Run from the
repository root with KTX tools and ImageMagick on PATH. Save the original
[Enhanced image of feather](https://commons.wikimedia.org/wiki/File:Enhanced_image_of_feather.jpg)
by Jen-yu Wang as `feather.jpg` in `Z`. It is licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The bake checks
the catalogue hash, crops a patch and keeps fine relief from the barbs.

```sh
C=art/blender/hen
timeout 210 "$B" -b --factory-startup -t 4 --python-exit-code 1 -P "$C/build.py" -- "$Z"
timeout 180 "$B" -b --factory-startup -t 4 --python-exit-code 1 -P art/gpu_textures.py -- "$Z/brown_hen.glb" "$Z/brown_hen.bc7.glb"
timeout 420 "$B" -b --factory-startup -t 4 --python-exit-code 1 -P "$C/review.py" -- "$Z" "$K" 8
for pose in look flap; do
  timeout 180 "$E" sheet "$Z/$pose" --local-exposure on --size 900x1080 --out "$Z/$pose"
done
timeout 120 python3 "$C/sheet.py" "$Z"
```

Blender projects the colour and tangent normals of overlapping curved
feathers onto the coat. A separate cutout atlas carries loose down, the
wing tips and the thin comb. The dark tail stays opaque. For a shape edit
alone, put `--geometry-only` before `"$Z"` in the first command to reuse
the two atlases.

Read `engine_brown_hen.png` at full size. The left column shows crops of
the drawing. Cycles reads the exported GLB. The engine reads the BC7 copy
with coverage kept in the feather mips. The bird stands in the same spot
for both poses so the two silhouettes are easy to compare.

The last check pans by half a pixel at 6 m. It reports new bright pixels
in a 162 by 128 crop around the bird, compared with the brightest of three
neighbours in the first shot. It can catch a stray glint in this pair.
It cannot test a whole flight.
