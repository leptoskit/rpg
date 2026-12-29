---
name: modelling-pipeline
description: The exact commands that take a model from a script to an optimised glTF and a picture in LeptosKit's renderer. Use when building, baking, compressing, exporting or test-rendering a model for this game, when choosing between Blender, Sculta, vork and Rust for a job, or when a model loads wrong, dark, bent or not at all in the engine.
---

# Modelling pipeline

What to make, and its budgets, are in [game-3d-modelling](../game-3d-modelling/SKILL.md). This skill is how to make it. The measurements behind it are in [docs/research/toolchain.md](../../../docs/research/toolchain.md).

## Pick the tool

| Job | Tool |
| --- | --- |
| Buildings, props, plants, terrain pieces, cloth | Blender, from a Python script |
| Cannons, fittings, guns, machines, furniture | Blender. Or Sculta for the shape, then `dress.py` in Blender for the surface |
| Characters, rigs, retargeted clips, blend shapes | Blender |
| Many variants of one finished design | Port its patches to Rust |
| Trailers and posters | vork or Blender Cycles |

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

For a hard-edged shape from any source, including Sculta:

```bash
blend art/blender/dress.py -- shape.glb out/cannon/cannon.glb
```

It unwraps the model and bakes worn iron or oiled wood on to it, chosen by each material's metallic value.

**Run Sculta only through `tools/sandbox/run`**, and only in [the reviewed version](../../../docs/research/tool-safety.md). The runner starts it inside the folder you name and lets it read only that folder, so copy the script there first. This makes `out/cannon/shape.glb`, ready for `dress.py`:

```bash
mkdir -p out/cannon && cp art/sculta/cannon.sculta out/cannon/
tools/sandbox/run sculta out/cannon eval --strict --scene --out shape.glb cannon.sculta
```

Without `--scene` it exports only the last part. If `sculta` is not on your `PATH`, put `TOOL_BIN=<path to sculta>` in front of the second command.

Sculta's colours are sRGB, but Blender's and glTF's are linear: `0.2` in Blender is `0.485` in Sculta.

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
| Colours far too dark, from Sculta | Linear values were given where it expects sRGB |
| Black cut ends or dark seams on instanced parts | The baked and placed copies have different normals. Split the mesh at the hard edge |
| A part is missing or see-through | Its winding is inside out. Set `flip` on the patch |
| Nearly black metal | Its base colour is too dark. Metal has no diffuse colour, so start iron at 0.2 linear |
| Vertex colours missing, from vork | It exports them as `_VORK_COLOR_0`, which nothing else reads |
