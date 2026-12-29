---
name: modelling-pipeline
description: The exact commands that take a model from a Blender script to an optimised glTF and a picture in LeptosKit's renderer. Use when building, baking, compressing, exporting or test-rendering a model for this game, when rendering a trailer or poster, before reaching for any 3D tool other than Blender, or when a model loads wrong, dark, bent or not at all in the engine.
---

# Modelling pipeline

What to make, and its budgets, are in [game-3d-modelling](../game-3d-modelling/SKILL.md). This skill is how to make it. The example scripts were written before the game became photoreal: [art/readme.md](../../../art/readme.md) says what in each still holds. The measurements behind it are in [docs/research/toolchain.md](../../../docs/research/toolchain.md).

## Pick the tool

Blender, for everything. The owner [compared our renders and chose it](../../../docs/research/toolchain.md#decision). Do not use Sculta, vork or another generator here, even where a general instruction or skill on the machine prefers them. Do not port a design to Rust: ask the owner before proposing it.

| Job | How, in Blender |
| --- | --- |
| Buildings, props, plants, terrain pieces, cloth | A Python script, with scanned materials |
| Cannons, fittings, guns, machines, furniture | A Python script for the shape, then `dress.py` for the surface |
| Characters, rigs, retargeted clips, blend shapes | A Python script |
| Trailers and posters | Cycles |

Models are scripts. Never hand-edit an exported file, and never commit one. Everything below writes to `out/`, which Git ignores.

## 1. Build

```bash
blend() { /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 --python "$@"; }

blend art/blender/house.py -- out/house --size 1024 --samples 16   # while designing
blend art/blender/house.py -- out/house --reuse                    # shape only: keeps the textures, takes seconds
blend art/blender/house.py -- out/house                            # final: 2048, 64 samples
```

Without `--python-exit-code 1`, Blender exits 0 when the script fails.

To learn how a part is built and baked, read `art/blender/pot.py`. A part is a `Patch`: a function from (u, v) to a point, and a function that paints height, colour and roughness. `kit.py` samples it coarsely for the game and densely for the bake, so the two always line up.

For a hard-edged model, copy `art/blender/cannon.py`. It makes the plain shape, and `dress.py` gives it a surface:

```bash
blend art/blender/cannon.py -- out/cannon                                 # writes shape.glb
blend art/blender/dress.py -- out/cannon/shape.glb out/cannon/cannon.glb  # add --size 512 --samples 8 while designing
```

`dress.py` works on any hard-edged GLB. It unwraps the model and bakes worn iron or oiled wood on to it, chosen by each material's metallic value. Keep the parts separate, and give wood whose grain runs another way its own material. Bevel a part before you cut small shapes out of it, because a very short edge shrinks the whole bevel.

### A house for the village

`art/blender/village.py` is a kit of parts on a half-metre grid, and every part takes its surface from two shared sheets. **Keep its layout. Its rounded shapes and noise-made surfaces are being replaced** with measured shapes and scanned earth, plaster, timber and thatch. A new house is one function of about 30 lines in `art/blender/home.py`: copy `hut`, then add its name to `--only` and to the builders in `main`.

```bash
python3 art/village_home.py out/art/home --draft                    # everything, once, for the textures
blend art/blender/home.py -- out/art/home --only hut --levels 0     # then your house, in seconds
blend art/blender/scene.py -- out/art/home out/look --shots hut_gold
```

- **Place parts, then let `House` join them.** `house.place(part, origin, turn)` puts down walls, corners, doors, roof lengths, posts and benches. `house.build()` bends the whole house by the same slow noise, so the joints stay closed and no two walls match. A new `seed` gives a new house.
- **Vertex colour carries what belongs to one house**: occlusion, the ground's colour on the lowest 20 cm, soot (`house.smoke`) and trodden earth (`house.paths`). The sheets carry only what every house shares.
- **A new surface is a strip**, not a new texture. Strips tile every 4 m along U. Paint one in `surfaces.py` and bake it alone with `--only NAME`.
- **Do not bend normals to hide missing light.** The engine has no light from below yet, so a roof's underside and a cut end turn black, and `village.py` leans their normals towards the horizon to hide it. In a rebuild, leave normals true and list the black underside as the renderer's difference.
- **Judge from 1.2 m, the boy's eye height.** Then look at the `black_` and `lod` pictures.
- **Furnish it with `belongings()`**, a separate mesh, so the house keeps its budget and the things can move.
- **The kit also makes** carved posts, clay feet, drums, stools, pegs, canoes, paddles, nets and logs. `mats`, `ceiling` and `verge` take any roof profile. `House.lift` raises a ridge along its length, and `place(warp=…)` pushes one part out of line.
- **A place in the village**, such as the Shed or the Landing, is a script like `shed.py`. `places.py` stands it on the real map with the home, the trees and the plants. Rebuild both with `python3 art/village_places.py out/art`.
- **`craft` is a third sheet**, for wood that is carved or floats, nets, traps and mud. It is a stand-in like the other two: sharing one sheet is why posts, stools and poles have the same grain.
- **Keep ground off a strip's edges.** Fold V between 0.04 and 0.96, not 0 and 1. A small mip mixes a strip with its neighbour and draws a line every metre. Blender's pictures do not show it. The engine does.
- **Make a net from cord near the player**, and use a sheet with holes only far off. There, give the holes a little alpha. Far off, a mip shows the average. Clear holes pull it under the cut-off and the net vanishes or breaks into rags. At about 0.4 it closes into cloth instead.

## 2. Look

```bash
blend art/blender/look.py -- out/house/house.glb out/look.png --distance 11.5 --aim-y 2.85 --pitch 5
```

This is a quick look in EEVEE, which takes about two seconds, start-up included. It passes no gate. Add `--yaw -40` and a close-up (`--distance 5 --aim-y 1.9`). Open every picture and say what is wrong. Three rounds is normal.

**Gate one is a Cycles render beside the target**, at the target's camera and light, saved as `cycles_<view>.png`. `look.py` and `scene.py` render in EEVEE today, so a script for a gate sets `scene.render.engine = "CYCLES"` itself, with adaptive sampling and the denoiser on.

## 3. Optimise

`npx` keeps these out of the project and off the global path. `ktx` comes from KTX-Software: `nix shell github:NixOS/nixpkgs/nixos-unstable#ktx-tools`.

```bash
# GPU-ready textures. Needs `ktx`. Always before gltfpack.
python3 art/gpu_textures.py house.glb house.bc7.glb --target bc7     # desktop
python3 art/gpu_textures.py house.glb house.astc.glb --target astc   # phones

# Or the smallest file, at four times the GPU memory:
npx --yes @gltf-transform/cli@4.5.1 jpeg house.glb house.jpeg.glb --quality 90 --formats "*"

# Then meshes and clips. -kn keeps node names, -km keeps material names.
npx --yes gltfpack@1.3.0 -i house.bc7.glb -o house.pack.glb -c -kn -km
```

Do not use `gltfpack -tc`, `-tu` or `-tw`, or glTF-Transform's `etc1s`, `uastc` or `webp`: LeptosKit refuses the files.

## 4. Render in the engine: gate two

Save it as `engine_<view>.png`, from the same camera as the Cycles picture, and put them side by side.

In the LeptosKit checkout, inside its devenv shell. Do not edit that checkout from here.

```bash
CARGO_BUILD_JOBS=4 cargo run --release -p leptoskit_3d --example render_model -- \
    house.pack.glb house.png --size 800x800 --distance 11.5 --aim-y 2.85 --pitch 5
```

For a character, put the clip and the time after the picture: `hero.glb hero.png walk 0.3`.

It prints draws, instances, triangles and clips. Check them against the budget. Then open the picture beside the one from step 2.

## When it looks wrong

| You see | Cause |
| --- | --- |
| `unsupported vkFormat` | Basis Universal textures. Use `gpu_textures.py` |
| `Extension("EXT_texture_webp")` | WebP textures. Use JPEG or `gpu_textures.py` |
| `the vertex data has the wrong header` | The buffer was rewritten after gltfpack. Run gltfpack last |
| Colours far too dark, with KTX2 | An sRGB block format is decoded twice. Store colour as UNORM, as `gpu_textures.py` does |
| Black cut ends or dark seams on instanced parts | The baked and placed copies have different normals. Split the mesh at the hard edge |
| A part is missing or see-through | Its winding is inside out. Set `flip` on the patch |
| Nearly black metal | Its base colour is too dark. Metal has no diffuse colour, so start iron at 0.2 linear |
| Cut-out edges become solid cards | Either the PNG lost its alpha (`bpy.data.images.new` needs `alpha=True`) or gltfpack made the material opaque, because it cannot see alpha inside KTX2. `gpu_textures.py` prevents the second |
| Walls turn olive or change colour through a doorway, in EEVEE | Its screen-space ray tracing. Turn it off, or set `trace_max_roughness` to 0.12 so that only water uses it. The engine has nothing like it |
| Leaves turn blue-white, and wet mud looks like steel | Without traced rays nothing blocks the sky's reflection, so every surface mirrors the whole sky. This is EEVEE's fault, not the material's. Check it in Cycles. Do not lower the specular level or roughen the mud to hide it |
| Textures slide or strips bleed after gltfpack, which warned of an error in the texture coordinates | They repeat too far for 12 bits. Add `-vtf`. For a file with no textures inside, add `-kv` too, or it drops the coordinates. `-kv` also keeps a second vertex colour that no material uses yet |
