# Engine gaps

What LeptosKit's 3D engine has and lacks for this game, read from `leptoskit/leptoskit` at `18aa26937` (29 December 2026), and brought up to date with `c6246ff20` on `feat/rpg-engine`, which added the real-time surface. Found by reading the frame function and searching for callers, not by running it. Correct this file when a run proves it wrong.

The [graphics research](research/graphics.md#what-reading-the-engine-added) read the first of those commits and names the code behind each fault. [The realism plan](research/realism.md) says what to build instead, and [in what order](research/realism.md#8-the-order-of-work). The numbers in brackets below, such as **(4)**, are the steps of that order.

## In the frame today

`leptoskit_3d::Renderer::render` draws glTF models (PBR, skins, morphs, meshopt, KTX2) with clustered point and spot lights, cascaded sun shadows, HDR bloom with AgX tonemapping and exposure, and image-based lighting. There is also a stylised path: toon bands, ink outlines and relief print.

Clustered lights, cascaded shadows and HDR post need the `Modern` tier: compute, storage buffers in fragment shaders, and `Rgba16Float` targets. WebGL2 gets the older forward path with a soft disc for a shadow.

### Faults in that frame

These also come from reading the code. Only those marked **run** have been reproduced, by [loading models](research/toolchain.md#problems-found-in-the-engine) at the same commit.

- **Objects off screen lose their shadows.** Shadow casters come from the list already culled to the camera.
- **Leaves cast solid rectangles.** The shadow pass ignores alpha.
- **Every cascade and spot light redraws every caster.** Four cascades can cost four full scenes.
- **Toon materials get no real shadows or clustered lights.** Only PBR materials do.
- **KTX2 support is narrow.** It refuses Basis Universal, supercompressed and array textures. Each GPU family needs its own files, and terrain cannot use layered textures. **Run** for Basis Universal.
- **Colour in an sRGB KTX2 block format is converted twice**, and comes out far too dark. `art/gpu_textures.py` stores it as UNORM until this is fixed. **Run.**
- **WebP textures are refused.** JPEG and PNG load. **Run.**
- **Colour textures are filtered before conversion to linear.** Mips and edges come out slightly dark.
- **No anisotropic filtering.** Paths blur at a low angle.
- **Normal maps read three channels.** Two-channel BC5 maps would be wrong.
- **MSAA does not smooth leaf edges**, because there is no alpha-to-coverage.
- **Ambient light stays at the built-in studio.** Only a test calls `bake_and_set_environment`.
- **HDR cannot reach the screen.** Every tone curve and `linear_to_srgb` stop at white. Colours are sRGB-encoded for any format not named `…Srgb`, and `Rgba16Float` is one of those, so an HDR window would show the wrong brightness. The upscaler stretches an encoded picture, and the interface is always 8-bit.
- **Pipelines are created synchronously.** The first sight of a new material can stall.
- **Material code is added by finding and replacing text.** `lighting.rs` inserts shadows and clustered lights into `shader.wgsl` by looking for exact lines. Two people cannot safely change shading at once until this becomes ordinary WGSL modules.

## Written, but nothing calls it

Public types whose only references are their own module and `lib.rs`. Treat each as unproven until it draws in a real frame.

| Where | What it is | What to do |
| --- | --- | --- |
| `screen_space.rs`, `taa_ss.wgsl` | Temporal AA, ambient occlusion, reflections | **Replace (4, 6, 8).** The occlusion is wrong by its arithmetic. The temporal pass has no upscaling and no test for newly uncovered pixels. The "Hi-Z" reflections march in even steps and ignore roughness. Keep the jitter sequence. |
| `gi_sky.rs` | Sky, haze, probes, particles | **Replace (1, 7, 8).** The sky and haze are CPU functions. The probes trace hand-placed spheres and boxes, never the scene. The particles are simulated and never drawn: finish those last. |
| `meshlet.rs`, `cull_hiz.wgsl` | Culling and automatic LODs | **Keep the culling, replace the LODs (9).** The culling shader ignores where an object stands. The LODs merge points on a grid, which tears surfaces. |
| `megabuffer.rs` | Shared geometry buffers, bindless materials | **Finish the buffers (9).** GPU culling needs them. Drop the bindless table: browsers have nothing like it. |
| `visbuffer.wgsl` | Visibility buffer | **Drop.** It needs bindless materials to be useful. |
| `compute_skin.rs` | Skinning once a frame, on the GPU | **Finish (4).** Shadows, the main view and motion all need the same result, this frame's and the last's. |
| `world_systems.rs` | Terrain, plant scatter, navmesh, crowds | Terrain and scatter are useful for **(9)**. The rest is not rendering. |
| `anim_ik.rs`, `audio.rs` in `leptoskit_game` | Blend spaces, IK, spatial sound | Useful, and not part of the rendering plan. |

## Missing from the picture

Worst first, by what it costs the eye. [Why, and the evidence](research/realism.md#1-what-separates-our-frame-from-a-modern-one).

1. **A sky that lights the world (1).** Nothing draws a sky. Ambient light is a grey studio with its own lamp, at a fixed angle.
2. **Light that bounces, and light that is blocked (4, 7).** No occlusion, no contact shadow, no global illumination.
3. **Shadows that can be trusted (2).** The three faults above, no soft edge that widens with distance, and nothing kept from one frame to the next.
4. **Surfaces that hold up close (3).** No detail maps, no height, no ground that blends, no wetness.
5. **A shared frame (4).** See the next section.
6. **Steady edges and a smaller picture inside (6).** No working temporal AA or upscaling, and no motion vectors for anything that moves by itself.
7. **Reflections of the scene, and haze that catches light (8).**
8. **HDR to the screen (5).** One place must own the output. wgpu 30 already supports the rest.
9. **Skin, eyes, hair, cloth and leaves as materials of their own (10).** What exists is a wrap term and a sheen.
10. **Detail at scale (9).** No LOD choice, no culling on the GPU, no texture streaming. Identical still meshes do share a draw.
11. **A world that takes marks (11).** No decals on anything that moves, no trodden ground, no plants that bend.
12. **A lens (12).** No depth of field, motion blur or colour grade.

## The shared frame

The water work is adding the first general seam to the renderer: linear `hdr_scene` colour and stored depth, for passes between the scene and post-processing. Shape it once, for everyone. **One seam after the scene is not enough.** Ambient occlusion and contact shadows must be ready *before* light is applied. Multiplied over a finished picture, they darken the sunlight too.

**What a frame offers:**

| Data | Format | Who needs it |
| --- | --- | --- |
| `hdr_scene`, linear, already multiplied by exposure | `Rgba16Float`; `Rg11b10Ufloat` on phones | Everyone |
| `depth`, one sample, stored, reversed so that far away is precise | `Depth32Float` | Everyone |
| `normal`, `roughness` and a 2-bit material class | `Rgb10a2Unorm` | Occlusion, reflections, decals, skin |
| `albedo` and one material value | `Rgba8Unorm`, holding sRGB-encoded colour | Lighting, bounce, decals |
| `motion`, for skinned, wind-blown and moved things too | `Rg16Float` | Temporal AA, motion blur, reflections |
| Smaller copies of depth | `R32Float` with mips | Occlusion, reflections, culling |
| Last frame's colour and depth | As above | Reflections, temporal AA |
| `reactive`: pixels history must not be trusted for, such as spray | `R8Unorm` | Temporal AA |
| One uniform: this and the last view, jitter, exposure, sun, wind, time | | Everyone |

The four colour targets drawn with the opaque scene count as 28 bytes a pixel. WebGPU promises [32](https://gpuweb.github.io/gpuweb/#dom-supported-limits-maxcolorattachmentbytespersample).

**Where a pass can join:**

1. `after_surfaces`: depth, normals and motion are ready and nothing is lit. Decals, wetness, occlusion, contact shadows.
2. `after_light`: the opaque scene is lit. Reflections, then sky and haze.
3. `transparent`: a copy of the lit scene can be read. **Water goes here**, with spray, smoke and glass. It writes motion and `reactive`.
4. `after_upscale`: full resolution, still linear. Motion blur, bloom, grade.

Then one output pass maps tones, lays the interface over at paper white and encodes for the surface. Nothing joins after it.

**Always draw through HDR.** Today the engine does so only when a post effect is on. Otherwise each material applies the tone curve itself, so haze, water and glass blend already-curved colours, and bloom cannot work. The game should turn HDR on once and never off. On a phone at 1280×720 with `Rg11b10Ufloat`, writing and reading the picture moves 7.4 MB a frame, or 0.22 GB/s at 30 fps (**computed**). We expect under half a millisecond; **no phone has been measured**. WebGL2 keeps the tone curve in its material shader.

## Missing from the game layer

https://github.com/leptoskit/leptoskit/pull/1794 is merged into `feat/rpg-engine`. It gives us a game in a window, a game in a browser, a scene kept from frame to frame, and frame times from the GPU. Still missing:

1. **Skinned characters.** Done since: `Character` blends motions, lays one over another, and puts hands and feet where they belong.
2. **Input.** No gamepad, no pointer lock, no touch sticks, no action mapping.
3. **Combat.** Motions can be laid over one another now, and a clip can carry labels for its moments. Still no root motion, weapon hit volumes or lock-on camera. The physics has no joints, so there are no ragdolls, and a body [falls through a ground made of triangles](physical-world.md#1-what-there-is-today) (**run**). Time can only be slowed for everything at once, so a hit cannot pause just the two fighters.
4. **Blood and wounds.** `Asset::project_decal_onto` in `procedural.rs` cuts a decal mesh to fit a still model on the CPU. Only tests call it. Nothing puts a decal on a moving, skinned character, or fades one over time. **(11)** provides the drawing.
5. **Large worlds.** No streaming of places as the player walks.
6. **Debugging.** `SceneInspectorSnapshot` reports counters. There is no pause, step, free camera, entity inspector or scenario loading.
