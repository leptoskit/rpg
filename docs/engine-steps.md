# Engine steps

The detail behind [the order of work](research/realism.md#8-the-order-of-work): what each step must show, how fast it must be, and briefs for the four that can start first. The engine was read at `c6246ff20` on `feat/rpg-engine`, and not run. Written on 29 December 2026.

## Two machines

| | M2 Max, 38 GPU cores | M4, 10 GPU cores |
| --- | --- | --- |
| Stands for | The best we aim at | An ordinary buyer's computer |
| Shown at | 2560×1440 | 1920×1080 |
| Drawn at, after step 6 | 1707×960 | 1280×720 |
| Shadows | Four cascades of 2048 | Three of 1536 |
| Triangles, camera and shadows | 6 million | 3 million |
| Occlusion; haze grid | Full size; 160×90×64 | Half size; 120×68×48 |

**Why the M4 gets its own settings.** It scores [9,807](https://beebom.com/apple-m4-benchmarks/) in 3DMark Wild Life Extreme, against [25,083](https://benchmarks.ul.com/hardware/tablet/MacBook+Pro+16%E2%80%9D+(M2+Max,+2023)+review) for the M2 Max in the same test's Unlimited form: about 2.6 times less. It has 56% of the pixels to draw, so work done for each pixel takes about 1.4 times as long, and work done for each triangle 2.6 times (**computed**). The M2 Max settings would take 20 ms or more there.

**Every limit below is an estimate** until its step is timed, by [this method](research/graphics.md#how-to-time-a-pass), on both machines. Steps 1 to 5 are drawn at full size, before upscaling exists: allow them 2.25 times the pixel cost until step 6.

## What each step must show

Cameras come from [the look targets](look-targets.md#camera-and-light), as height and full-frame lens at 16:9. In degrees, top to bottom, 28 mm is 39.8, 35 mm is 32.3, 40 mm is 28.4 and 50 mm is 22.9. "Landing" is `landing_lod0`, golden hour, sun at 8°, camera 1.45 m and 28 mm, beside `target_01`.

| Step | Scene and camera | Beside | The one difference that must show | M2 Max, ms | M4, ms |
| --- | --- | --- | --- | --- | --- |
| 0 Modules | Every existing test | Itself | None | 0 | 0 |
| 1 Sky, sun, air | Landing | 01 | A warm sky with a low sun, and a far bank paler than the near post | 0.5 | 0.4 |
| 2 Shadows | Landing | 01 | The shelter's long shadow, with its thatch fringe drawn in it | 1.8 | 2.2 |
| 3 Surfaces | Waterline: 1.20 m, 35 mm, down 55° | 02 | Wet silt shines beside dry clay that does not | 0.3 | 0.3 |
| 4 Shared frame | Landing | 01 | Posts, pots and canoes sit on the ground, and the roof darkens inside | 3.8 | 3.7 |
| 5 Output | Patches, then Landing | 01 | The sun's glint is brighter than any white on the desktop | 0.6 | 0.7 |
| 6 Upscaling | Landing, walking 1.4 m/s | 01 | Net and fringe are thin, whole and still | 1.1 | 1.4 |
| 7 Bounce | Landing, under the shelter | 01 | The underside of the thatch is warm | 0.4 | 0.5 |
| 8 Reflections, lit haze | Landing; then the Spring: 1.28 m, 28 mm | 01, 06 | A broken sun path on wet prints; then shafts between trunks | 1.3 | 1.1 |
| 9 Scale | Landing with the village behind, walked end to end | 01 | Nothing pops, at the triangle counts above | Saves | Saves |
| 10 Materials | Boy laughing: 1.15 m, 50 mm | 04 | Light comes through the rim of his ear | 0.5 | 0.4 |
| 11 Marks | Waterline, after ten steps | 02 | Prints pressed in and filled with water | 0.2 | 0.2 |
| 12 Lens | Parents: 1.40 m, 40 mm | 05 | Both faces sharp, the wall behind soft | 0.4 | 0.4 |
| Water | Waterline | 02 | Mud seen through a hand's depth | 2.5 | 2.2 |
| Smoke, spray | Fire: 1.03 m, 35 mm | 07 | Smoke lit by the fire | 0.4 | 0.3 |
| **Total** | | | | **13.8** | **13.8** |

## What the first steps share

Agree this before starting. Step 0 leaves the four functions as empty places. If it lands without them, each step adds its own first, as a commit that changes no pixel.

| Owner | Function | Who calls it |
| --- | --- | --- |
| 1 | `sky_radiance(direction, roughness)`, `irradiance(normal)`: the only ways to read the environment | Materials, water, haze |
| 1 | `haze(color, world_position)` | Everything drawn, before the tone curve |
| 2 | `sun_visibility(world_position, normal, view_depth)`: needs no material | Materials, water, haze, particles |
| 3 | `read_surface(…) -> Surface`, and a second for clearcoat, sheen and transmission, behind their mask bit | Lighting; the G-buffer in step 4 |

**What the sun and sky hand over.** One `Sky` value in `leptoskit_3d`, sent like the other settings:

```rust
pub struct Sky {
	/// Toward the sun or moon, in world space, unit length.
	pub toward_sun: [f32; 3],
	/// Half its width in the sky, in radians: 0.00465 for the sun.
	pub sun_radius: f32,
	/// Its light on a surface that faces it, in lux, for linear red, green and blue.
	pub sun_illuminance: [f32; 3],
	/// The light of the rest of the sky on level, open ground, in lux.
	pub sky_illuminance: f32,
	/// Linear colours. `sky_illuminance` sets how bright they are.
	pub zenith: [f32; 3],
	pub horizon: [f32; 3],
	pub cloud: [f32; 3],
	/// Linear. Lit ground below the horizon, until step 7.
	pub ground: [f32; 3],
	/// Metres at which haze has hidden 98% of contrast.
	pub visibility: f32,
	/// Exposure value at ISO 100.
	pub ev100: f32,
}
```

- **Existing uniforms keep their meaning.** `light_direction` and `light_color` carry this sun, `sh` this sky, and the environment cube this sky's reflections. Old shading code then works as it is, and shadows and water read the same sun as materials.
- **New at the end of `Globals`,** with the tests for both shader variants run, flat and stereo: `sun_radius`, `pre_exposure` = 1 ÷ (1.2 × 2^EV), and haze density = 3.912 ÷ visibility.
- **Everything in the linear picture is already multiplied by `pre_exposure`,** once, on the CPU: sun, sky, lamps and glowing surfaces. Raw lux does not fit: at golden hour the sun's disc is 440 million cd/m², and a half float ends at 65,504.
- **The sun is never in the environment cube.** Direct light already counts it. Its glow is.

**Slots are nearly full** (**read**). All four bind groups are used. A fragment may read 16 textures, and we read up to 10. A vertex may have 16 attributes: static meshes use 14, skinned ones all 16.

**To switch one effect off for timing,** keep a dim lamp in the scene. With no lamp and no shadows the engine drops Forward+ altogether, and the difference measures the wrong thing.

## Brief 1: sky, sun, exposure and air

| | |
| --- | --- |
| Owns | New `sky.rs` and sky module; `environment.rs`; `ibl.rs`, `ibl.wgsl`; `write_globals` and the background draw in `renderer.rs`; a `Sky` setting in `protocol.rs`, `sanitize.rs`, `world.rs`, `client.rs`, and the game's `render3d.rs` and `scene_sync.rs` |
| Must not touch | `lighting.rs`, `shadow_csm.wgsl`, `upload.rs`, `ktx2.rs`, `post.rs`, `post.wgsl`, `presenter.rs`, `hud.rs`, `upscale.rs` |
| Judged on | Landing beside `target_01`; sky alone beside Blender |
| Limit | 0.5 ms on M2 Max, 0.4 on M4, haze included. Redrawing the cube: under 1 ms, spread over frames, only when the sun or clouds change |
| Time it by | `Sky` against `Backdrop::Color`, in turn, in one run |
| Hands on | The table and `Sky` above, to 2, 3, 5, 7, 8 and water |

**Build.** `sky()` from [scene.py](../art/blender/scene.py) as one function, written in WGSL and again in Rust. WGSL draws the sky behind the scene, and into a 128-pixel cube with blurred mips. Rust works out `sh`, so nothing is read back from the GPU, and bakes the cube for WebGL2. Then the disc, its glow, haze and pre-exposure.

**Traps**

1. **Port the noise from Cycles, never from Blender's own source.** Blender is GPL. Cycles' [noise.h](https://github.com/blender/cycles/blob/main/src/kernel/svm/noise.h) is BSD-3-Clause and [fractal_noise.h](https://github.com/blender/cycles/blob/main/src/kernel/svm/fractal_noise.h) Apache-2.0. Keep both notices.
2. **Axes.** Blender's up is Z and ours is Y: its (x, y, z) is our (x, −z, y). The clouds' 5.5 stretch is upward.
3. **There are two skies in `scene.py`.** Port the one the camera sees. The other lights the scene, up to 3.7 times too strongly. Shade will come out darker than in the Blender pictures. Do not add fill to match: steps 4 and 7 deal with it.
4. **Compare linear values, not PNGs.** The Blender pictures went through the PBR Neutral curve. Keep that curve in the engine until step 5.
5. **Exposure is applied twice** if `settings.exposure` still reaches `post.rs`, or `params.x` in the shader. With a `Sky` set, send both 1.
6. **`irradiance()` returns light ÷ π,** not lux.
7. **The built-in studio has its own lamp.** A scene with a `Sky` must never fall back to it.
8. **Every other app must look the same.** The backdrop is transparent by default, augmented reality depends on that, and a device's light probe still wins over the sky.
9. **Haze takes the colour of the sky behind it,** near the horizon, or the far bank gets an outline. Use 900 m for the Landing, as `scene.py` does. The light table's 2 km is too clear for the target.
10. **Write "far away" once,** as a constant. Step 4 turns depth round.

**Proof.** Sky alone within 2% of Blender's linear values at noon, afternoon and gold. π × `irradiance(up)` within 5% of 6,000 lux at gold and 20,000 at noon. Then the Landing, and every old test picture unchanged.

## Brief 2: sun shadows

| | |
| --- | --- |
| Owns | `lighting.rs`, `shadow_csm.wgsl`, the `sun_visibility` module; `build_primitive`, `draw_shadow_casters` and the call to `prepare_and_record` in `renderer.rs`; the shadow vertex layouts in `gpu.rs`; `ShadowConfig` |
| Must not touch | The sky files, `upload.rs`, `ktx2.rs`, `read_surface`, `post.*`, the game's `realtime` folder |
| Judged on | Landing beside `target_01`; then leaf shade in the Square, 1.55 m, 28 mm, sun 58°, beside `target_03` |
| Limit | 1.8 ms on M2 Max, 2.2 on M4, drawing the maps and reading them |
| Time it by | Shadows on and off with a lamp present. The `csm_cascade_*` timers rank the cascades |
| Hands on | `sun_visibility` to materials, haze, water and particles; a caster list by view, which 9 replaces with GPU culling |

**Build.** A caster list of its own, culled for each cascade. A fragment stage for cut-out materials only. Softness from the sun's width. A fade at the far end. Redraw the far cascades less often only if the limit is missed.

**Traps**

1. **Culled things have no pose.** `build_primitive` returns before it stores joints and morphs, so a person behind the camera would cast a rest pose. Store first, then choose views.
2. **Keep casters out of `draws`.** Statistics, outlines, stencils and sorting all read it.
3. **A low sun reaches far.** At 8° a 15 m palm throws a shadow 107 m. The near cascade looks back only 20 m, or three times its radius. Clamp casters' depth to the near plane (`DEPTH_CLIP_CONTROL`, which we do not request yet), or fit the plane to the casters.
4. **Three biases add up:** 2 constant and 2 slope in the pipeline, 0.0005 in map units, and 2 cm along the normal. Map units mean a different distance in each cascade. Use one offset, in that cascade's own texels.
5. **Offset along the real surface normal.** Today it is the normal *after* the normal map, which speckles.
6. **Softness is in metres, not texels,** or it jumps between cascades. The sun blurs 9.3 mm for each metre to the caster: 13 cm at the tip of a 2 m post's shadow at 8°.
7. **All pixels use the same nine samples,** which shows as bands. Turning them at random shows as grain until step 6. Use 16, turned in a small fixed pattern.
8. **Cut-out casters need UVs and the material group.** The shadow layout has only positions and normals. Keep solid casters free of a fragment stage.
9. **Do not move the sun in steps** to save redraws. At 8°, a tenth of a degree moves that palm's shadow tip 1.35 m.
10. **Shadows stop dead at 60 m.** Use 120 for the Landing and fade the last tenth.
11. **Cascades fit the first view only.** Water draws a second, mirrored one. It must read the same maps, and see light past their edge.
12. **Spot lights redraw every caster,** for each of up to 16. Cull by cone.

**Proof.** A tree behind the camera shades the same pixels as when it is in view. A card with half its area cut out passes half the light, within 3%. Bare ground shows no speckle at 4°, 8° and 60°. A post's shadow starts within 2 cm of its foot.

## Brief 3: surfaces

| | |
| --- | --- |
| Owns | `upload.rs`, `ktx2.rs`, `image.rs`, the surface module; material reading in `asset.rs` and `gltf/mod.rs`; the material layout in `gpu.rs` |
| Must not touch | `lighting.rs`, the sky files, `write_globals`, `post.*`, the game's `realtime` folder. Shading formulas stay as they are |
| Judged on | The Waterline beside `target_02`; then the Landing's path at a low angle |
| Limit | 0.3 ms on both, over today's materials, with the ground filling half the screen |
| Time it by | The ground's blended material against a plain one, in turn |
| Hands on | `Surface`, which 4 writes to the G-buffer and 11 marks; `wetness`, which rain and water set |

**Build, in this order:** colour formats and linear mips; anisotropic filtering; two-channel normals; leaf cover in mips; a tiling detail normal; ground that blends clay and mud by height; wetness.

**Traps**

1. **What a texture is for decides its format, not what its file says.** `gpu_textures.py` stores colour as plain numbers, to dodge the double conversion. Upload every colour texture as sRGB, whatever the file claims, and both old and new files come out right. Remove `srgb_to_linear` from the two reads, base colour and glow, in the same commit.
2. **Textures are cached by image alone.** One used as colour here and as data there needs two uploads.
3. **`half_size` averages encoded colour, and ignores alpha.** Convert to linear and weight by alpha, or leaves get dark edges.
4. **An unsupported texture silently becomes white.** Say so in the log, and fail in tests.
5. **Anisotropy needs linear filters throughout,** or wgpu refuses the sampler. Leave `nearest` ones at 1. Start at 8.
6. **Always rebuild a normal's third channel.** One path then serves both BC5 and old maps.
7. **The Landing's ground reads one strip of a shared sheet.** At a low angle, filtering reaches into the next strip. The ground needs its own repeating textures, as layers, which `ktx2.rs` refuses today.
8. **The ground's second vertex colour arrives as `COLOR_1`, which the engine reads as line weight.** Red is wet, green is mud, blue is wear. Give it its own meaning with a material flag. Static meshes have two free slots, and skinned ones none.
9. **The first vertex colour is already darkened where it is wet.** Darkening again gives black mud. Take it out of [landing.py](../art/blender/landing.py) in step with this change.
10. **Wetness lowers roughness and darkens colour. It does not raise reflectance.** Aim for 0.72–0.92 on dry clay, 0.18–0.38 on wet silt and 0.04–0.10 on pools.
11. **Shiny detail sparkles until step 6.** Widen roughness in the mips by how much the normals there disagree.
12. **Every textured test picture will change a little.** Show them all, before and after, as one set to approve.

**Proof.** One picture as PNG and as KTX2 agrees within 1 in 255. A fine black and white checker reads as 188 from afar, not 128. A leaf card keeps its cover at 40 m, within 5%. BC5 and three-channel normals agree within 2 in 255. Then wet silt beside dry clay.

## Brief 5: one output

| | |
| --- | --- |
| Owns | `post.rs`, `post.wgsl`; `surface.rs` in `leptoskit_gpu`; `presenter.rs`, `upscale.rs` and `hud.rs` in the game's `realtime` folder |
| Must not touch | `lighting.rs`, the sky files, `upload.rs`, `ktx2.rs`, the surface module |
| Judged on | The patches below; then the Landing beside `target_01`, on an HDR display and on a standard one |
| Limit | 0.6 ms on M2 Max, 0.7 on M4, with bloom and exposure metering |
| Time it by | 8-bit window against HDR window, in turn |
| Hands on | A linear picture, before the tone curve, for 6 to upscale and 12 to blur and grade |

**Build.** `Renderer` draws into a linear `Rgba16Float` picture and never learns the window's format. One last pass maps tones to the screen's peak, lays the interface over at paper white, and encodes. One value decides everything else: surface format, colour space, encoding, peak, and the interface's brightness. [What each platform offers](research/graphics.md#hdr-output-by-platform).

**Traps**

1. **`prefer_hdr` alone gives wrong brightness.** `Rgba16Float` counts as "not sRGB" in `post.rs`, `renderer.rs` and `shader.wgsl`, so all three would encode, on to a linear surface.
2. **Fixing the encoding is not enough.** `linear_to_srgb`, AgX and ACES in `post.wgsl` all stop at white.
3. **Browsers want the opposite of Metal:** encoded values, and `ExtendedSrgb` asked for by name. wgpu's `Auto` never gives HDR there.
4. **`upscale.rs` stretches a finished, encoded picture.** Move the stretch before the tone curve.
5. **The interface is 8-bit and encoded.** Decode it in the last pass. Compare how its soft edges blend: linear light makes them look thinner or bolder.
6. **Headroom changes** with brightness, battery and which screen the window is on. Ask often, and ease to the new peak.
7. **Transparent windows and augmented reality** need the alpha this pass writes today.

**Proof, without trusting a screenshot**

1. Draw patches at 0.5, 1, 2, 4 and 8 through the real pass into a texture, and read the numbers. On a linear surface 0.5 must read 0.5, not 0.735. Values above 1 survive, up to the peak.
2. With no headroom, the HDR picture equals the standard one within 1 in 255.
3. Ask macOS for the headroom in use before the window opens, and while it shows the patches. It should rise.
4. Look at the panel. Our white matches white in an ordinary app beside it. A camera with locked exposure, or a light meter, gives the ratio of the 4× patch to it.
