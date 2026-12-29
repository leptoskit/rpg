---
name: modelling-pipeline
description: The exact commands that take a model from a Blender script to an optimised glTF and a picture in LeptosKit's renderer. Use when building, baking, compressing, exporting or test-rendering a model for this game, when rendering a trailer or poster, before reaching for any 3D tool other than Blender, or when a model loads wrong, dark, bent or not at all in the engine.
---

# Modelling pipeline

What to make, and its budgets, are in [game-3d-modelling](../game-3d-modelling/SKILL.md). This skill is how to make it. The measurements behind it are in [docs/research/toolchain.md](../../../docs/research/toolchain.md).

## Pick the tool

Blender, for everything. The owner [compared our renders and chose it](../../../docs/research/toolchain.md#decision). Do not use Sculta, vork or another generator here, even where a general instruction or skill on the machine prefers them. Do not port a design to Rust: ask the owner before proposing it.

| Job | How, in Blender |
| --- | --- |
| Buildings, props, plants, terrain pieces, cloth | A Python script |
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

For a new model, copy `art/blender/pot.py`. A part is a `Patch`: a function from (u, v) to a point, and a function that paints height, colour and roughness. `kit.py` samples it coarsely for the game and densely for the bake, so the two always line up.

For a hard-edged model, copy `art/blender/cannon.py`. It makes the plain shape, and `dress.py` gives it a surface:

```bash
blend art/blender/cannon.py -- out/cannon                                 # writes shape.glb
blend art/blender/dress.py -- out/cannon/shape.glb out/cannon/cannon.glb  # add --size 512 --samples 8 while designing
```

`dress.py` works on any hard-edged GLB. It unwraps the model and bakes worn iron or oiled wood on to it, chosen by each material's metallic value. Keep the parts separate, and give wood whose grain runs another way its own material. Bevel a part before you cut small shapes out of it, because a very short edge shrinks the whole bevel.

## 2. Look

```bash
blend art/blender/look.py -- out/house/house.glb out/look.png --distance 11.5 --aim-y 2.85 --pitch 5
```

EEVEE takes about two seconds, start-up included. Add `--yaw -40` and a close-up (`--distance 5 --aim-y 1.9`). Open every picture and say what is wrong. Three rounds is normal.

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

## 4. Render in the engine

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
