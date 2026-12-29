# Engine gaps

What LeptosKit's 3D engine has and lacks for this game, read from `leptoskit/leptoskit` at `18aa26937` (29 December 2026). Found by reading the frame function and searching for callers, not by running it. Correct this file when a run proves it wrong.

The [graphics research](research/graphics.md#what-reading-the-engine-added) read the same commit. It names the code behind each fault below, and [puts the work in order](research/graphics.md#engine-work-for-the-village-slice-in-order).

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
- **MSAA does not smooth leaf edges**, because there is no alpha-to-coverage. Its targets are never marked transient, which costs memory.
- **Ambient light stays at the built-in studio.** Only a test calls `bake_and_set_environment`.
- **Pipelines are created synchronously.** The first sight of a new material can stall.

## Written, but nothing calls it

Public types whose only references are their own module and `lib.rs`:

| Feature | Where |
| --- | --- |
| Temporal AA, ambient occlusion, screen-space reflections | `screen_space.rs` |
| Physical sky, froxel fog, irradiance volume, GPU particles | `gi_sky.rs` |
| Meshlet culling, LODs, Hi-Z | `meshlet.rs` |
| Shared geometry buffers and bindless materials | `megabuffer.rs` |
| Heightfield terrain, foliage scatter, navmesh, crowds | `world_systems.rs` |
| Compute skinning | `compute_skin.rs` |
| Blend spaces, two-bone and FABRIK IK | `leptoskit_game/src/anim_ik.rs` |
| Spatial audio sync | `leptoskit_game/src/audio.rs` |

Treat each as unproven until it draws or runs in a real frame. The ambient-occlusion pass looks wrong by its arithmetic: rewrite it and test it, do not just switch it on. Several of these are [best left alone for now](research/graphics.md#what-to-leave-alone-and-why).

## Missing

1. **A game on the web.** `leptoskit_game`'s host, renderer and `GameSession` are compiled out on `wasm32`.
2. **A game in a window.** `GameRenderer3d::render_frame` returns RGBA read back from the GPU. There is no real-time window or surface.
3. **A retained scene.** Each frame removes and respawns every node, which costs time and resets animation.
4. **Skinned characters in the game layer.** `Mesh3d` has no clip, blend or bone attachment, and clips replace each other rather than layer.
5. **Input.** No gamepad, no pointer lock, no touch sticks, no action mapping.
6. **Sky and fog.** No shader draws either, so the background is a flat colour. The sky and fog in `gi_sky.rs` are CPU functions.
7. **Large worlds.** No streaming, no LOD selection, no foliage or wind, no terrain material blending, no water. Identical still meshes do share a draw.
8. **Combat.** No animation layers or masks, so a character cannot aim while walking. No root motion, animation events, weapon hit volumes or lock-on camera. The physics has no joints, so there are no ragdolls. Time can only be slowed for everything at once, so a hit cannot pause just the two fighters.
9. **Blood and wounds.** `Asset::project_decal_onto` in `procedural.rs` cuts a decal mesh to fit a still model on the CPU. Only tests call it. Nothing puts a decal on a moving, skinned character, or fades one over time.
10. **Debugging.** `SceneInspectorSnapshot` reports counters. There is no pause, step, free camera, entity inspector or scenario loading.
