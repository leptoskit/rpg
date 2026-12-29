# The first village in leaf

Species, sizes, wind and movement here stand. The leaves, bark and triangle counts are below our [photoreal goal](art-direction.md) and are to be replaced, starting from scanned plants and bark.

## Square kit

Make a [`Grove(out, level)`](../art/blender/place/plants.py) per scene. Call `put` with `palm`, a name, the foot position in metres, a seed, scale and turn in radians. Reuse the seed to share meshes. Each fruit bunch detaches. Add `rosette` and `vine` to local batches. A vine can follow a surface point by point. Leaf nodes carry `wind = bend_phase`.

Levels run from 0 through 3. The oil palm has 24 green fronds and 97 pairs of leaflets per frond. Level 1 has 21 fronds with 30 pairs each. Levels 2 and 3 use folded fronds from `forest_bake.atlas(out)`. Old fronds hang below the fruit. The Square's silk-cotton tree has eight roots. Levels 0 and 1 keep the same crown, gaps and wind.

The Shed and Landing share [split palm](../art/blender/place/palm.py). Lay each bundle with local Y down the slope. Fold loose ends over the last pole. The Shed ties twelve short courses under four poles on each slope. Its 1024 × 512 map keeps the dry half of [the leaf sheet](../art/blender/place/blades.py). Double the first UV coordinate for that map. Light passes through the same fibres on both faces.

[The woodland kit](../art/blender/woodland) uses [two CC0 sources](../assets/woodland.json). Bend individual Pachira leaves along the path. Use `card_bake.bake(out)` to capture a bush, a sapling and an island tree from eight sides. The bush and sapling grow from the same scan, with 10 to 17 cm blades. Two extra views keep the closest sprays sharp. Only the back row uses the island tree.

Place the views with `cards.plant`. The near pair meets at a fork. Leave gaps between groups and give the trunks real depth. Keep the colour, normal and surface maps at 2048 square on the web. Alpha clips both faces. Red in the surface map stores occlusion for the renderer. Cycles traces its own shadows. The three leaf materials pass light using the same colour as the front of the leaf.

The [texel check](../art/blender/woodland/texels.py) reads the triangles and UVs from each export. It allows one pixel per tree texel at 2560 by 1440, even at a corner of the widest or longest lens. The test covers the whole 24 by 40 m yard, another five metres for the camera and 20 cm for wind. Recheck those bounds in a new place.

Shape references are the [oil palm profile](https://apps.worldagroforestry.org/usefultrees/pdflib/Elaeis_guineensis_UGA.pdf) and [silk-cotton leaves](https://www.nparks.gov.sg/florafaunaweb/flora/2/7/2797). The palm atlas comes from the game's own blades. The bark uses the [pinned scan](../assets/landing-scans.json) with shallower cracks and small lichen colonies.

## Earlier forest study

The Square has one silk-cotton tree. Give it 12,000 / 6,000 / 3,000 triangles. The eight root walls need room for a boy between them, and the long low arm and double leader must still separate at 200 m. The mesh uses 11,994 / 5,550 / 2,698. The other trees fit 5,000 / 2,500 / 1,000. Turn the two-triangle fourth level towards the camera about the vertical axis. Cull low plants before their leaves disappear.

Play `Shy` once when the boy rushes in. The two morphs take the 21 cm rosette through a cup to a closed bud in 0.34 s. The first plant starts opening six seconds after the trigger and takes 0.78 s. The twenty plants in `patch.glb` share one level-one mesh and start opening 64 ms apart. Return to the static patch afterwards. LeptosKit draws it once at rest and twenty times in motion. Place the carried clod's origin at the soil line between the boy's hands. The mangrove passage follows Blender Y (glTF Z) through the origin.

## One wind

On these meshes read `TEXCOORD_1` as maximum horizontal bend in metres and phase in turns, leaving `COLOR_0` for pigment and occlusion. For a unit horizontal wind direction D, use the resting world position P and seconds t to compute `s = 2.7*t - 1.5*dot(P,D)`. After morphing, add `strength*D*u*(0.48 + 0.32*sin(s) + 0.20*sin(2.1*s + 6.283185*v))` in world space in both colour and shadow passes.

Opt in by asset. The loader copies UV0 into UV1 when UV1 is absent. Blender inverts V on export, so the script stores `1 - phase`. The clip reads that same channel back. Wind, the approach trigger and automatic level changes still need a game system.

## Two materials

The 1024² leaf atlas comes from folded blades, veins, stems and fruit rendered from above. Pixel bounds start at the lower left in Blender. Each pair gives the lower and upper corners.

| Cell | Bounds | Cell | Bounds |
| --- | --- | --- | --- |
| Silk-cotton | 0,512 – 512,1024 | Oil frond | 704,0 – 1024,1024 |
| Broadleaf spray | 0,256 – 256,512 | Shy leaflet | 516,704 – 700,1010 |
| Fruit | 36,36 – 216,216 | Plantain and prayer plant | 512,192 – 704,680 |
| Fern | 256,0 – 512,512 | Plain tint | 536,24 – 680,168 |

Use two-sided MASK at 0.5. The packer restores covered area per cell down to 16², then across the whole atlas. The last levels can represent only whole texels. Use the same cutoff in shadows and enable alpha-to-coverage with MSAA. For backlighting use thickness 0.35 on blades and 1 on fruit, stems and bark. Add diffuse yellow-green (`#9db04a`, converted to linear) times sun radiance, visibility, `max(0,-dot(N,L))` and `1 - thickness` using the outward normal before any face flip. This lighting is a shader proposal.

The bark repeats a two-metre relief tile with colour, tangent normal and packed occlusion, roughness and metalness. The four 1K BC7 or ASTC maps with mips take 5.33 MiB together. The far cards replace both materials with one more 1K cut-out sheet. Standalone GLBs embed their maps for the loader. Share them by content when building a village, or each model will pay again for identical bytes.

## Rebuild

Use Blender 5.1, KTX-Software 4.4 and the npm cache for gltfpack 1.3.0. From the repository root, use a directory reserved for the plants. The packer processes every GLB there.

```sh
out=out/art/forest
forest_blend() {
    script=$1
    shift
    timeout 600 blender -b -t 4 --factory-startup --python-exit-code 1 \
        --python "art/blender/$script.py" -- "$out" "$@"
}
forest_blend forest_bake
forest_blend forest
forest_blend forest_distance
timeout 60 npx --yes gltfpack@1.3.0 -v
forest_blend forest_pack
forest_blend forest_look
forest_blend forest_scenes
forest_blend forest_scenes --clip
timeout 120 ffmpeg -y -framerate 24 -i "$out/frames/%04d.png" -frames:v 216 -threads 4 -c:v libx264 -pix_fmt yuv420p -crf 16 "$out/forest-wind.mp4"
```

For the village backdrop build the [village kit](../art/readme.md) and pass `--hut out/art/home/hut_lod1.glb` to the stills command. For a comparison keep the earlier `shade.png` as `shade-before.png`. Build [render_model](../.agents/skills/modelling-pipeline/SKILL.md) in LeptosKit, then run `uv run --no-project --with pillow python art/blender/forest_sheet.py "$out" --renderer "$renderer"` with its executable path. This writes the sheet and a local manifest with relative URLs and SHA-256 hashes.

To add a species, register a function of the detail level in `PLANTS` in [forest.py](../art/blender/forest.py). Use `Plant.tube` for stems and `plume` or `spray` for cut-outs. Anchor bend at zero and fan the normals away from the crown. Add any new cell to [the bake](../art/blender/forest_bake.py) and the coverage regions in [the packer](../art/blender/forest_pack.py). Give the plant a camera in both studies and a free cell in [the distance sheet](../art/blender/forest_distance.py) if it needs one.

## Photographs for observation

No photographs enter the bakes. The references include [silk-cotton in Ghana](https://commons.wikimedia.org/wiki/Category:Ceiba_pentandra_in_Ghana), [bark in Benin](https://commons.wikimedia.org/wiki/File:Pied_de_Ceiba_pentandra.jpg), [Biophytum](https://www.gbif.org/occurrence/6551788175) for the invented shy leaf, [oil palm in Nigeria](https://commons.wikimedia.org/wiki/Category:Elaeis_guineensis_in_Nigeria), [iroko](https://www.gbif.org/occurrence/5830602684), [red mangrove](https://www.gbif.org/occurrence/6188052250), [plantain](https://www.gbif.org/occurrence/6441678566), [sword fern](https://www.gbif.org/occurrence/5897857052), [Thaumatococcus](https://www.gbif.org/occurrence/6147486221) and [Guinea grass](https://www.gbif.org/occurrence/4607418679).
