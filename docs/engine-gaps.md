# Engine gaps

What LeptosKit's 3D engine has and lacks for this game, read from `leptoskit/leptoskit` at `18aa26937` (29 December 2026). Found by reading the frame function and searching for callers, not by running it. Correct this file when a run proves it wrong.

## In the frame today

`leptoskit_3d::Renderer::render` draws glTF models (PBR, skins, morphs, meshopt, KTX2) with clustered point and spot lights, cascaded sun shadows, HDR bloom with AgX tonemapping and exposure, and image-based lighting. There is also a stylised path: toon bands, ink outlines and relief print.

Clustered lights, cascaded shadows and HDR post need the `Modern` tier: compute, storage buffers in fragment shaders, and `Rgba16Float` targets. WebGL2 gets the older forward path with a soft disc for a shadow.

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

Treat each as unproven until it draws or runs in a real frame.

## Missing

1. **A game on the web.** `leptoskit_game`'s host, renderer and `GameSession` are compiled out on `wasm32`.
2. **A game in a window.** `GameRenderer3d::render_frame` returns RGBA read back from the GPU. There is no real-time window or surface.
3. **A retained scene.** Each frame removes and respawns every node, which costs time and resets animation.
4. **Skinned characters in the game layer.** `Mesh3d` has no clip, blend or bone attachment, and clips replace each other rather than layer.
5. **Input.** No gamepad, no pointer lock, no touch sticks, no action mapping.
6. **Large worlds.** No streaming, no LOD selection, no instanced foliage or wind, no terrain material blending, no water.
7. **Combat.** No animation layers or masks, so a character cannot aim while walking. No root motion, animation events, weapon hit volumes, ragdolls or lock-on camera.
8. **Blood and wounds.** `ProjectedDecal` in `procedural.rs` cuts a decal mesh to fit a still model on the CPU, and a render test covers it. Nothing puts a decal on a moving, skinned character, or fades one over time.
9. **Debugging.** `SceneInspectorSnapshot` reports counters. There is no pause, step, free camera, entity inspector or scenario loading.
