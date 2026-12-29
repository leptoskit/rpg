# Which tools make our 3D models

29 December 2026. Found by making the same house and pot four ways, a ship's gun two ways and a walking character once, then loading all of them in LeptosKit. The commands are in the [modelling-pipeline skill](../../.agents/skills/modelling-pipeline/SKILL.md).

## Decision

**Blender is the tool for all 3D work on this game**: modelling, baking, rigging and offline renders, trailers included. The owner decided this on 29 December 2026.

The reason is the look. The owner compared our renders and prefers Blender's, even though it is slower. It is also the only tool here that did every job: rounded earth, real straw, painted surfaces, unwrapping, baking, a rig, a retargeted walk and face shapes.

- **Sculta is not used on this game.** Our script for the ship's gun is now [`cannon.py`](../../art/blender/cannon.py), in Blender.
- **vork is not used for this game**, for stills or for video.
- **A Rust port of a finished design is not planned.** Ask the owner before proposing one.

The rest of this page is the record of what we tested before the decision. Praise for another tool below is a finding, not advice to use it. What we checked before running Sculta and vork is in [tool-safety.md](tool-safety.md).

## Which tool for which job

| Job | Use | Notes |
| --- | --- | --- |
| Village buildings | Blender | Rounded shapes and baked straw |
| Lisbon's buildings | Blender | Not tested |
| Props | Blender | Paint, wear and hollows need textures |
| Ships' fittings, cannons, guns, machines | Blender | One script for the shape, then `dress.py` for the surface |
| Terrain | Blender | Not tested. It has to match the engine's heightfield |
| Characters, clips, blend shapes | Blender | The only one that carried a skin, a clip and morphs into the engine |
| Foliage | Blender | Not tested |
| Look development | Blender Cycles beside the target, then LeptosKit beside Cycles | The [two gates](../art-direction.md#draw-the-target-then-match-it). EEVEE is for quick looks only. |
| Trailers and posters | Blender Cycles | Not tested in motion |

## How the others compared

**vork and Sculta do different jobs.** For making models, Sculta was better at shapes, and much faster to write and run. For surfaces and pictures, vork was better: it paints textures and renders finished frames, and Sculta does neither. Neither replaces Blender, because neither can bake a detailed model on to a simple one or rig a character.

**Rust was a surprise.** A small program painted the same patches straight into textures and came within a whisker of Blender, about 30 times faster. Only the straw looked worse. But it has no unwrapping, no rigging and no way to look at your work.

## How each one looks

All judged in LeptosKit, at the same size and from the same camera.

- **Blender: good.** The silhouette is clear and leans a little. The plaster has courses, cracks and flecks. The thatch is made of straws, even close up. Someone would believe a hand made it.
- **Rust: nearly the same.** Plaster, paint and wood match Blender's. The straw looks combed, because it is drawn and not baked from strands. The pot's black paint is too worn.
- **vork: good paint, weaker shape.** Its shaders made plaster and pattern as rich as Blender's. The thatch reads as planks, its cut ends smear, and with no occlusion everything floats.
- **Sculta: charming, but a toy.** The form is as good as the others after a few passes. The surface is flat colour: no straw, no cracks, no grain. That could suit a game with a simpler look. It is not the one in our [art direction](../art-direction.md).
- **Sculta then Blender: the best gun.** One general script gave the plain model worn edges, rust in the hollows and wood grain.

What is still wrong with the Blender house:

- It is round. The village is now set on the Nigerian coast, where rectangular houses with palm thatch are common. The house was finished when that was decided, so it stays as a test and is not a design for the village.
- Bundle ends are too dark in the engine, and repeat if you look for it. There are four of them.
- The wall texture has about 380 texels per metre across and 200 up. Our target is 512. A real village house should use the tiling textures and trim sheet our budgets ask for, not one unique 2048 set.
- It has two levels of detail. The budget asks for four.

## Measurements

Apple M2 Max, 12 cores, macOS. Other agents were using the same Mac, so each time is a median with the load average beside it. A quiet machine would be faster. Treat gaps under two times as noise.

### Building the assets

| | Blender | Rust | vork 0.9.7 | Sculta 0.6.0 |
| --- | --- | --- | --- | --- |
| House, full build | 81.5 s (load 97) | 4.2 s with the pot (load 163) | 17.2 s textures (67), 1.2 s shape (164), 0.4 s export | 0.04 s (54) |
| Pot, full build | 45.9 s (96) | in the figure above | in the figure above | 0.03 s (54) |
| House triangles, LOD0 / LOD1 | 7,576 / 1,704 | 7,278 / 1,640 | 7,404 / none made | 8,000 / none made |
| Pot triangles | 1,276 | 1,278 | 1,336 | 1,492 |
| House file, uncompressed | 13.5 MB | 13.9 MB | 10.9 MB | 0.2 MB |
| Pot file, uncompressed | 3.1 MB | 2.7 MB | 5.2 MB | 0.05 MB |
| House draw calls | 1 | 1 | 5 | 23 |
| Textures | 2048 set, 1024 set | 2048 set, 1024 set | 14 images, 6 images | none |

Runs: three for Blender and vork, five for Rust and Sculta. Blender baked at 64 occlusion samples. Its first bake on a new machine took 144 s, because Cycles compiles its GPU code once. vork's first texture run took 45 to 54 s for the same reason. Dressing the Sculta cannon in Blender took 13.9 s (load 75). While designing, Blender's `--reuse` rebuilds only the shape: 2 to 4 s early on, 13.3 s at load 249.

### Is Sculta 80 times faster than Blender?

Its README says 77 to 89 times, for start-up and export. On the same cannon, run in turn:

| | Sculta | Blender | Ratio |
| --- | --- | --- | --- |
| Load about 60, nine runs each | 0.027 s | 1.15 s | 43 |
| Load 54 to 116, five runs each | 0.041 s | 3.9 s | 96 |

So the claim is fair. Sculta's times include its sandbox. But it saves about one second per run, and the runs were never the slow part. **Getting a good result was.** By the session's clock:

| Route | Elapsed, script to accepted result | Rounds of looking |
| --- | --- | --- |
| Blender house, pot and shared kit | about 12 min | 5 on the house, 3 on the pot |
| vork house and pot | about 6 min, plus a fix later | 3 |
| Sculta house, pot and cannon | about 6 min | 5 |
| Rust house and pot | about 3 min | 1 |

These are an agent's minutes, not a person's. The order matters too: Blender came first and paid for the design. The others copied it, and Rust had the least left to decide.

### One look at the house, 800 × 800

| Renderer | Samples | Render | Whole command |
| --- | --- | --- | --- |
| Blender EEVEE | 32 | 0.28 s, first 0.74 s | 2.3 s (load 133) |
| Blender Cycles, denoised | 64 | 5.1 s | 22.8 s (199) |
| vork `std/final` | 8 | 2.2 s in an open session, first 4.8 s | 5.2 s (121) |
| vork `std/previs`, clay only | default | 0.03 s in an open session | not measured |
| LeptosKit | its own | not separated | 0.46 s (169) |
| Sculta preview | 2× supersampled | not separated | 0.06 s (54) |

These renderers do not do the same work, so this is the cost of a look and not a ranking.

### Files after optimising

Sizes in bytes. "Mesh" is `gltfpack -c`. The rest add a texture format on top.

| | Original | Mesh | + JPEG 90 | + BC7 or ASTC 4×4 | + ETC1S | + UASTC |
| --- | --- | --- | --- | --- | --- | --- |
| Blender house | 13,544,072 | 13,143,788 | 3,425,416 | 16,911,720 | 1,995,992 | 11,672,764 |
| Blender pot | 3,053,452 | 3,012,024 | 645,748 | 4,210,760 | 456,872 | 2,671,272 |
| Cannon, Sculta then Blender | 4,505,824 | 4,120,636 | 1,198,620 | 4,276,228 | 686,536 | 3,162,968 |
| Rust house | 13,882,124 | 13,547,148 | 2,745,224 | | | |
| vork house | 10,853,092 | 10,366,052 | 2,185,624 | | | |
| Sculta house | 206,996 | 92,456 | | | | |
| Walking character | 301,648 | 91,708 | | | | |
| **Loads in LeptosKit** | yes | yes | yes | yes, with care | **no** | **no** |

- Textures are nearly all of the weight. Mesh compression alone saves 3% on the house and 70% on the character.
- BC7 files are larger than PNG on disk, but use a quarter of the GPU memory: 16 MB for a 2048 set with mips, against 64 MB for JPEG or PNG. Brotli brings the BC7 house to 11.5 MB.
- **Sent as BC7 with Brotli, one unique house is over half of the phone's 20 MB download.** As JPEG it is a sixth. This is the best argument for shared tiling textures.
- LOD1 repeats LOD0's textures inside its own file. A real build should share them.

### Which glTF features survived

| Feature | Blender | Rust | vork | Sculta |
| --- | --- | --- | --- | --- |
| UVs | yes | yes | yes, written by hand | only with `unwrap()` |
| Normals and tangents | yes | yes | tangents by hand | tangents only with `unwrap()` |
| Base colour, normal, ORM maps | yes | yes | yes | **no: plain values only** |
| Occlusion map | yes | yes | not in these files | no |
| Vertex colour as `COLOR_0` | yes | yes | no, `_VORK_COLOR_0` | yes |
| Shared copies of a mesh | not used | not used | not used | yes, 204 instances |
| Skin, clip, morphs | yes | not attempted | not tested | not in its scene language |

After gltfpack, each kept these features and drew the same picture in LeptosKit. The largest RMS difference was 0.8% of full scale.

## What Sculta can and cannot do

- **Rounded, hand-made shapes: further than expected.** Sweeps, lathes and noise gave a leaning wall, a soft plinth and curved bundles. It insists on watertight solids, so every mistake was reported with a line number. That is its best quality.
- **Our textures: possible.** `unwrap()` made five charts with almost no stretch on a test part, and an exported model takes a texture in Blender. Sculta itself cannot attach one.
- **Normal, occlusion and roughness maps: no.** Its language has no image input. Materials are single values.
- **Hard edges: very good.** The gun took 17 lines, against 51 in Blender. The two look the same. Blender also got it right first time, so the gain is comfort and not ability.
- **A trap:** colours are sRGB. Values copied from Blender come out far too dark.

**Would its author's other tools change the answer?** Not yet. This is from their documentation only; they were not downloaded or run. [Hullyeah](https://github.com/wrong-nebula/hullyeah) describes retopology, UV charts and baking of normal, ORM and colour maps. [BoneDry](https://github.com/wrong-nebula/bonedry) describes rigs, walk cycles, retargeting and face morphs. On paper they fill Sculta's two largest gaps. Nothing in them describes painting a surface: straw, plaster or pattern would still need another tool. All three were weeks old when we looked.

## What vork can and cannot do

- **Licence:** the `LICENSE` file in the installed release says MIT or Apache-2.0. Other descriptions of it as unfree are out of date. Read it again on upgrade: the installed version moved from 0.9.4 to 0.9.7 during this work, and both say the same.
- Shaders are its strength. One 87-line file painted the plaster, pattern and wood.
- It has no unwrapping, and no bake from one model to another. Occlusion had to be a hand-written ray-tracing shader.
- Its exporter refuses to multiply a texture by a vertex colour, and renames vertex colours so that the engine ignores them. That is why its house has no shading under the eaves.

## Characters

A CC0 character took a CC0 walk made for a different skeleton, gained two face shapes, and arrived in LeptosKit with its skin (41 joints), clip and both morphs. Import took 4.0 s, retargeting 0.1 s and export 0.2 s, measured once.

It proves the path and is not good animation. The body leans forward and the smile is crude. Blender has no built-in retargeting, so this used about 60 lines of our own. That step needs proper work before the first real character.

| Asset | Author | Licence | SHA-256 |
| --- | --- | --- | --- |
| Barbarian, from [Adventurers 1.0](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0) | Kay Lousberg | CC0 | `cefc311a0e10c7858b6141f5ada7e33268727564fb8ac1347aab97d000669cc6` |
| `Walk_Loop`, from the [Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html) | Quaternius | CC0 | `d1cb4537efa4c06a953ca951e5935062f88c2580ac68e45045592d587bddb43d` |

The second file came from a mirror on GitHub. The licence was read on the author's page and in the file that came with it. Neither asset is in the game.

## LeptosKit against Blender

The same house, side by side:

- Shape, pattern, normal maps and vertex colour match.
- The test renderer has no ground, sky or cast shadow, only a soft disc. Most of the difference in mood comes from that.
- Surfaces that face down are much darker in LeptosKit. Thatch ends go nearly black where Blender shows straw lit by the ground.
- The straw is duller and greener without a warm sun.

### Problems found in the engine

1. **Colour in sRGB KTX2 blocks is decoded twice** and comes out far too dark. The shader converts it, and so does the block format. Storing colour as UNORM is a correct workaround today, and `gpu_textures.py` does it. Fixing the engine will need that script changed on the same day.
2. **Basis Universal KTX2 is refused**, both ETC1S and UASTC. This is what every common tool writes. The refusal is clear: `unsupported vkFormat`.
3. **WebP is refused.** JPEG works.
4. **A GPU without the block format gets a placeholder and no error.** Read in `upload.rs`, not run.
5. `render_model` cannot set morph weights, so testing a face needs a file for each expression.

## Workarounds worth knowing

- Bundles of thatch had black ends until each was split into two meshes at the cut. Otherwise the placed copies have different normals from the one that was baked.
- The `gltfpack` on npm compresses meshes but not textures.
- `gpu_textures.py` must run before gltfpack, which moves the buffers it compresses.

## Not tested

A browser: every engine picture came from the native renderer. Also phones, frame time, foliage, terrain, cloth, sculpting, a rectangular house, more than one light, vork for motion, and any model with more than two levels of detail.
