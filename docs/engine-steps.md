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

## The judge

Every step is judged with the look bench, `rpg-look`, which is being built now: `sheet` puts target, Cycles and engine side by side, and `time` measures. It reads a place's `look.json`, which holds the cameras, sun, sky, exposure and curve that the Cycles picture used. **That file is right wherever it and a page here disagree.**

The bench needs these cameras. Where a place is not modelled yet, its settings are the guesses in [the look targets](look-targets.md#camera-and-light), and its row waits.

| Camera | Height, lens, sun | Target | Judges steps |
| --- | --- | --- | --- |
| Landing | `wide` in its `look.json`: 1.34 m, 28 mm, down 5.5°, sun at 5° | 01 | 1, 2, 4, 5, 8 |
| Landing, walking | The same, moving along the path at 1.4 m/s | 01 | 6, 9, and every timing |
| Under the shelter | To be placed: the underside of the thatch fills the top half | 01 | 7 |
| Waterline | `waterline` in the same file: 38° top to bottom, down 37° | 02 | 3, 11, water |
| Square | 1.55 m, 28 mm, sun at 58° | 03 | 2, for leaf shade |
| Boy, laughing | 1.15 m, 50 mm, sun at 60° | 04 | 10 |
| Parents | 1.40 m, 40 mm, sun at 45° | 05 | 12 |
| Spring | 1.28 m, 28 mm, sun at 55° | 06 | 8, for light shafts |
| Fire | 1.03 m, 35 mm, no sun | 07 | Smoke, and lamps |
| Sky alone | The whole sky, at noon, afternoon, gold and the Landing's 5° | Blender's sky | 1 |
| Patches | Flat squares of known brightness | Numbers | 5 |

## What each step must show

| Step | Camera | Beside | The one difference that must show | M2 Max, ms | M4, ms |
| --- | --- | --- | --- | --- | --- |
| 0 Modules | Every existing test | Itself | None | 0 | 0 |
| 1 Sky, sun, air | Landing | 01 | A warm sky with a low sun, and a far bank paler than the near post | 0.5 | 0.4 |
| 2 Shadows | Landing | 01 | Shadows of the posts, Dad and the boy run toward us, sharp at the foot and soft by a hand's width where they end | 1.8 | 2.2 |
| 3 Surfaces | Waterline | 02 | Wet silt shines beside dry clay that does not | 0.3 | 0.3 |
| 4 Shared frame | Landing | 01 | Posts, pots and canoes sit on the ground, and the roof darkens inside | 3.8 | 3.7 |
| 5 Output | Patches, then Landing | 01 | The sun's glint is brighter than any white on the desktop | 0.6 | 0.7 |
| 6 Upscaling | Landing, walking | 01 | Net and fringe are thin, whole and still | 1.1 | 1.4 |
| 7 Bounce | Under the shelter | 01 | The underside of the thatch is warm | 0.4 | 0.5 |
| 8 Reflections, lit haze | Landing; then the Spring | 01, 06 | A broken sun path on wet prints; then shafts between trunks | 1.3 | 1.1 |
| 9 Scale | Landing, walking, with the village behind | 01 | Nothing pops, at the triangle counts above | Saves | Saves |
| 10 Materials | Boy, laughing | 04 | Light comes through the rim of his ear | 0.5 | 0.4 |
| 11 Marks | Waterline, after ten steps | 02 | Prints pressed in and filled with water | 0.2 | 0.2 |
| 12 Lens | Parents | 05 | Both faces sharp, the wall behind soft | 0.4 | 0.4 |
| Water | Waterline | 02 | Mud seen through a hand's depth | 2.5 | 2.2 |
| Smoke, spray | Fire | 07 | Smoke lit by the fire | 0.4 | 0.3 |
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

### The Landing's light

From its `look.json`, turned into our units (**computed**). **One Blender unit is 2,170 lux, in every scene.** We took that from clear air, which passes 14,600 lux of sun at 5°, when this sun had a strength of 10.2. Its strength is now 11.55, which makes 17,500 lux.

| `Sky` field | Value |
| --- | --- |
| Sun height, width | 5°, 0.48°, so `sun_radius` is 0.0042 |
| `sun_illuminance` | 25,100, 16,300, 6,600 |
| `sky_illuminance` | 4,100, added up from its saved sky, `cycles_sky.exr` |
| `ev100` | 10.3, for Blender's +0.5 |

**Not EV 12.1.** The [light table](art-direction.md#village) sets that for golden hour, with the sun at 8° and twice the light. Here the ground gets about 5,600 lux, and EV 12.1 would draw it more than three times too dark. For any place: `ev100` = log2(lux per Blender unit ÷ 1.2) − Blender's exposure.

### One curve for every picture

**Use AgX with Medium High Contrast everywhere.** A picture from Blender and one from the engine can be compared only through the same curve. This one leaves room for light: a surface twice as bright as white paper shows at 78% of full white, where PBR Neutral has already used 96%. And Blender has the same curve for HDR screens (**run**, in Blender 5.1).

| Where | What it does |
| --- | --- |
| Blender | View `AgX`, look `AgX - Medium High Contrast`. Exposure goes in `look.json`. Six scripts still set PBR Neutral: `scene.py`, `look.py`, `places.py`, `forest_look.py`, `goat_look.py` and `goat_review.py` |
| Engine, before step 5 | The same curve, as step 5's first commit, merged alone and early. A new mode: other apps keep theirs. Until it lands, compare linear values only |
| Step 5, standard screen | No change |
| Step 5, HDR screen | The same picture up to mid-grey. Above that, multiply by peak^*g*, from the table below |

| Stops above mid-grey | 0 | 0.5 | 1 | 1.5 | 2 | 2.5 | 3 | 4 | 5.5 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *g* | 0 | 0.03 | 0.12 | 0.25 | 0.41 | 0.56 | 0.69 | 0.88 | 1 |

*Peak* is how many times brighter than paper white the screen can go now. At 1 this is the standard picture. At 10 it is Blender's `AgX - HDR 1000 nits`, for greys. Take the stops from the brightest channel, before the curve, so that hues hold. Colours are not checked, and nobody has seen it on a screen yet.

- **The engine's own AgX is another curve.** Over 4,000 test colours it differs from Blender's by 10 in 255 on average, and by 60 at worst.
- **A formula of ours matches:** greys within 1 in 255, colours 0.8 on average, 95% within 4, and 35 for the most saturated. Take the matrices from [Filament](https://github.com/google/filament/blob/main/filament/src/ToneMapper.cpp) (Apache-2.0, keep the notice). Multiply stops from mid-grey by 1.2, which is the contrast. Then use a true S-curve, x ÷ (1 + x^1.5)^(2/3), with slope 2.4 at mid-grey, reaching black at −10 stops and white at +6.5, and raise the result to 2.4 for linear light. The engine's polynomial is only near it.
- **Do not copy Blender's tables.** [Their repository](https://github.com/EaryChow/AgX) states no licence.

### The ground's masks and layers

The art follows this table, and step 3 reads it. It replaces the vertex colours that `places.md` describes for the old Landing.

**One mask for each place:** `<place>_mask.ktx2`, linear, BC7 (send PNG if that is easier), 2,048 pixels over 40 m, so 2 cm each. The Landing's 32 by 40 m ground fits. It is laid on by position, not by UVs: the image's first corner at `origin_xz`, columns toward +X, rows toward −Z. Every level of detail then shares it.

| Channel | Means | 0 | 255 |
| --- | --- | --- | --- |
| Red | Wetness | Dry | Soaked. Damp is about 128 |
| Green | Silt | All clay | All silt |
| Blue | Wear | Untouched | Trodden hard, or dragged over |
| Alpha | Standing water in isolated pockets and prints | None | 5 cm deep or more |

The creek has its own water level. The Landing clears every positive depth connected to the creek through a shared texel edge before it bakes alpha. `normal_scale` multiplies tangent-space XY on the three layer normals before renormalising. Use 1 when absent. Tile normals already carry their own glTF scale.

**Three layers,** with room for a fourth: 0 `dry_clay`, 1 `damp_clay`, 2 `wet_silt`. Silt shows by green. Clay goes from layer 0 to layer 1 as red goes from 40 to 128. Where two meet, the taller grain wins. Each layer is three KTX2 files, all of one size (2,048) and one repeat (about 2 m, on `TEXCOORD_0`):

| File | Format | Channels |
| --- | --- | --- |
| `<layer>_colour` | BC7, sRGB | Colour **when dry**; alpha is height, 0 the deepest and 255 the highest point of that layer |
| `<layer>_normal` | BC5 | X and Y, with green up (OpenGL) |
| `<layer>_surface` | BC7, linear | Red occlusion, green roughness **when dry**, blue how much water it soaks up. Never metal |

- **Nothing is darkened for water in the art:** not the colour, not the vertex colour, not the roughness. The engine does it from red. Lighten a scan that was taken wet. Vertex colour is white, or variation that has nothing to do with water.
- **Dry roughness is already in green.** The bake uses `0.25 × scan.G + 0.5625` for all three layers and the standalone glTF. Apply that formula only when baking.
- **Use the same wet response on all three layers**, including silt. With red wetness in [0, 1], interpolate linear colour towards dry colour × `wet_colour` and roughness towards `wet_roughness`. Blue in the surface map is reserved for later absorption. Apply standing water from mask alpha separately.
- **Dry clay hardly shines.** Interpolate `specular.dry` to `specular.wet` by wetness squared. Scale F0 and F90 alike. This replaces the fallback `KHR_materials_specular.specularFactor` of 0.034. Without this weight the low sun's shine on the Landing's path is 32 times too strong, and the clay looks like pale concrete (**run**).
- **Relief finer than the mesh**, such as the rim of a print, goes in each tile's tangent-space normal map on `TEXCOORD_1`, 0 to 1 across the tile. The Landing uses 1,024 pixels within reach and 256 beyond.
- **It fits:** 53 MB for the mask and three layers, and four more textures in the shader, 14 of 16.
- **Each ground material** carries the following fields in glTF `extras.ground`. The same keys sit at the top level of `ground.json` beside the model.

```json
{
  "mask": "landing_mask.ktx2",
  "origin_xz": [-18, 5],
  "size_m": 40,
  "layers": ["dry_clay", "damp_clay", "wet_silt"],
  "normal_scale": 0.39,
  "specular": { "dry": 0.034, "wet": 0.65 },
  "wet_roughness": 0.258,
  "wet_colour": [0.55, 0.61, 0.64]
}
```

### Triangles for each view

The [limits](#two-machines) of 6 and 3 million include every shadow. Half is for the camera. This is what the art may put in one view, with the nearest levels chosen:

| In view | M2 Max | M4 |
| --- | --- | --- |
| The place, within 60 m | 1,200,000 | 600,000 |
| *of which ground* | *250,000* | *125,000* |
| People, with hair and clothes | 700,000 | 350,000 |
| Everything beyond 60 m | 600,000 | 300,000 |
| Water, grass, marks, tools in hand | 500,000 | 250,000 |
| **Camera total** | **3,000,000** | **1,500,000** |

- **250,000 for the ground is right.** With 4 m tiles, two near tiles at 2.5 cm, eight at 5 cm and fourteen at 10 cm come to 249,600. So one tile holds at most 51,200. Each level doubles the spacing: 12,800, then 3,200.
- **The ground receives shadows and does not cast them,** except the cut edge of the bank. At four cascades that saves up to a million triangles.
- **The Landing, checked.** With that ground its export falls from 1.62 million to 923,000, of which 673,000 cast. On the M2 Max that is 3.6 million with all four cascades drawn in full: it fits, with 2.4 million left for people, village and water. On the M4 it is 2.9 million of 3, before anyone stands in it. So **the M4 starts one level lower,** at 460,000, or 1.5 million with its shadows.
- **Far casters can be coarse.** The sun's blur hides anything finer than about 1% of the way from caster to shadow: 1 m, at 100 m. Pick a caster's level by that distance.

### Slots and timing

**Slots are nearly full** (**read**). All four bind groups are used. A fragment may read 16 textures, and we read up to 10. A vertex may have 16 attributes: static meshes use 14, skinned ones all 16.

**To switch one effect off for timing,** keep a dim lamp in the scene. With no lamp and no shadows the engine drops Forward+ altogether, and the difference measures the wrong thing.

## Brief 1: sky, sun, exposure and air

| | |
| --- | --- |
| Owns | New `sky.rs` and sky module; `environment.rs`; `ibl.rs`, `ibl.wgsl`; `write_globals` and the background draw in `renderer.rs`; a `Sky` setting in `protocol.rs`, `sanitize.rs`, `world.rs`, `client.rs`, and the game's `render3d.rs` and `scene_sync.rs` |
| Must not touch | `lighting.rs`, `shadow_csm.wgsl`, `upload.rs`, `ktx2.rs`, `post.rs`, `post.wgsl`, `presenter.rs`, `hud.rs`, `upscale.rs` |
| Judged on | Two judges for the sky, and both must pass: the numbers, and **the owner's eye**. Then the Landing beside `target_01` |
| Limit | 0.5 ms on M2 Max, 0.4 on M4, haze included. Redrawing the cube: under 1 ms, spread over frames, only when the sun or clouds change |
| Time it by | `Sky` against `Backdrop::Color`, in turn, in one run |
| Hands on | The table and `Sky` above, to 2, 3, 5, 7, 8 and water |

**Build.** `sky()` from [scene.py](../art/blender/scene.py) as one function, written in WGSL and again in Rust. WGSL draws the sky behind the scene, and into a 128-pixel cube with blurred mips. Rust works out `sh`, so nothing is read back from the GPU, and bakes the cube for WebGL2. Then the disc, its glow, haze and pre-exposure.

**The second judge.** The sky is the one thing the owner already likes, so matching it by eye counts as much as the 2%. Make one sheet: the Blender sky he approved beside ours, at noon, afternoon and gold. The left half keeps its old curve, because that is the picture he liked. Show it to him before the step is called done.

**Traps**

1. **Port the noise from Cycles, never from Blender's own source.** Blender is GPL. Cycles' [noise.h](https://github.com/blender/cycles/blob/main/src/kernel/svm/noise.h) is BSD-3-Clause and [fractal_noise.h](https://github.com/blender/cycles/blob/main/src/kernel/svm/fractal_noise.h) Apache-2.0. Keep both notices.
2. **Axes.** Blender's up is Z and ours is Y: its (x, y, z) is our (x, z, −y). The clouds' 5.5 stretch is upward. To check: the brightest point of `cycles_sky.exr` is 5.0° up and 8.4° right of −Z.
3. **There are two skies in `scene.py`.** Port the one the camera sees. The other lights the scene, up to 3.7 times too strongly. Shade will come out darker than in the Blender pictures. Do not add fill to match: steps 4 and 7 deal with it.
4. **The new curve fades the sky he likes.** His pictures used PBR Neutral, which shows the golden horizon as `#EFC07D`. AgX shows the same light as a duller `#D3B998`. Change the sky's colours, not the curve. Solving back through AgX for what he saw brings four of the five main colours back exactly, and the golden horizon to `#EBBE7C` (**computed**). That horizon needs linear 1.74, 0.81, 0.004, so check that its light does not turn the ground too orange.
5. **Exposure is applied twice** if `settings.exposure` still reaches `post.rs`, or `params.x` in the shader. With a `Sky` set, send both 1.
6. **`irradiance()` returns light ÷ π,** not lux.
7. **The built-in studio has its own lamp.** A scene with a `Sky` must never fall back to it.
8. **Every other app must look the same.** The backdrop is transparent by default, augmented reality depends on that, and a device's light probe still wins over the sky.
9. **Haze takes the colour of the sky behind it,** near the horizon, or the far bank gets an outline. Use 2,810 m for the Landing, as its `frame.py` does, and not the light table's 2 km. The sun's glow in the haze has a strength of its own: trees shade the air close by, so at full strength it pales the ground a few metres away.
10. **Write "far away" once,** as a constant. Step 4 turns depth round.

**Proof.** The ported `sky()`, with Blender's own colours, within 2% of Blender's linear values at noon, afternoon and gold, and of the Landing's `cycles_sky.exr`, which is linear and can be read directly. The owner's yes to the sheet. π × `irradiance(up)` within 5% of 6,000 lux at gold, 28,000 at noon and 4,100 at the Landing. Then the Landing, and every old test picture unchanged.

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
3. **A low sun reaches far.** At the Landing's 5°, a 15 m palm throws a shadow 171 m, a 4 m roof 46 m and a 2 m post 23 m. The near cascade looks back only 20 m, so it loses even the post. Gather casters toward the sun as far as the tallest one ÷ sin(sun height): 172 m here, 215 m at dawn's 4°. **Do not move the near plane back to match.** The fixed bias in trap 4 would grow from 2 cm to 9 cm, and shadows would leave their feet. Clamp casters' depth to the near plane instead (`DEPTH_CLIP_CONTROL`, which we do not request yet).
4. **Three biases add up:** 2 constant and 2 slope in the pipeline, 0.0005 in map units, and 2 cm along the normal. Map units mean a different distance in each cascade. Use one offset, in that cascade's own texels.
5. **Offset along the real surface normal.** Today it is the normal *after* the normal map, which speckles.
6. **Softness is in metres, not texels,** or it jumps between cascades. The Landing's 0.48° sun blurs 8.4 mm for each metre to the caster (the real sun, 9.3): 19 cm at the tip of a 2 m post's shadow, and 1.4 m at the palm's.
7. **All pixels use the same nine samples,** which shows as bands. Turning them at random shows as grain until step 6. Use 16, turned in a small fixed pattern.
8. **Cut-out casters need UVs and the material group.** The shadow layout has only positions and normals. Keep solid casters free of a fragment stage.
9. **Do not move the sun in steps** to save redraws. At 5°, a tenth of a degree moves that palm's shadow tip 3.5 m.
10. **Shadows stop dead at 60 m.** Use 120 for the Landing, whose far bank is 105 m away, and fade the last tenth. The lower sun does not change this: it is how far away we *see* shadows, and trap 3 is how far they *come from*.
11. **Cascades fit the first view only.** Water draws a second, mirrored one. It must read the same maps, and see light past their edge.
12. **Spot lights redraw every caster,** for each of up to 16. Cull by cone.
13. **The far bank can shade the whole Landing.** At 5°, anything there more than 9 m above our ground, in line with the sun, does. If the Landing goes dark when trap 3 is fixed, compare with Cycles before calling it a bug.
14. **The smallest shadows are not yours.** At 5° a 1 cm clod throws 11 cm. No map holds that: step 4's short march to the sun does.

**Proof.** A tree behind the camera shades the same pixels as when it is in view. A card with half its area cut out passes half the light, within 3%. Bare ground shows no speckle at 4° (dawn), 5° (the Landing), 8° (golden hour elsewhere) and 58° (the Square). At 5°, a 2 m post still shades the ground 20 m away, and its shadow starts within 2 cm of its foot.

## Brief 3: surfaces

| | |
| --- | --- |
| Owns | `upload.rs`, `ktx2.rs`, `image.rs`, the surface module; material reading in `asset.rs` and `gltf/mod.rs`; the material layout in `gpu.rs` |
| Must not touch | `lighting.rs`, the sky files, `write_globals`, `post.*`, the game's `realtime` folder. Shading formulas stay as they are, except that specular strength also scales F90 |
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
7. **Follow [the mask table](#the-grounds-masks-and-layers) exactly,** because the art is being made to it. `ktx2.rs` refuses array files, so load the layers' separate files and stack them into three arrays. Refuse sets whose sizes, formats or mips differ, and say which file.
8. **Do not build this on the old `landing_lod0`.** Its ground reads one strip of a shared sheet, its first vertex colour is already darkened where it is wet, and its second arrives as `COLOR_1`, which the engine reads as line weight. The new model replaces all three.
9. **Data is not colour.** Read the mask, normals and surface maps as linear. An sRGB mask turns damp (128) into nearly dry (55).
10. **Wetness lowers roughness, darkens colour and brings back the shine** that dry clay lacks. It never raises reflectance above an ordinary surface's. Aim for 0.72–0.92 on dry clay, 0.18–0.38 on wet silt and 0.04–0.10 on pools.
11. **Shiny detail sparkles until step 6.** Widen roughness in the mips by how much the normals there disagree.
12. **Every textured test picture will change a little.** Show them all, before and after, as one set to approve.

**Proof.** One picture as PNG and as KTX2 agrees within 1 in 255. A fine black and white checker reads as 188 from afar, not 128. A leaf card keeps its cover at 40 m, within 5%. BC5 and three-channel normals agree within 2 in 255. Then wet silt beside dry clay.

## Brief 5: one output

| | |
| --- | --- |
| Owns | `post.rs`, `post.wgsl`; `surface.rs` in `leptoskit_gpu`; `presenter.rs`, `upscale.rs` and `hud.rs` in the game's `realtime` folder |
| Must not touch | `lighting.rs`, the sky files, `upload.rs`, `ktx2.rs`, the surface module |
| Judged on | The curve against Blender's; the patches below; then the Landing beside `target_01`, on an HDR display and on a standard one |
| Limit | 0.6 ms on M2 Max, 0.7 on M4, with bloom and exposure metering |
| Time it by | 8-bit window against HDR window, in turn |
| Hands on | A linear picture, before the tone curve, for 6 to upscale and 12 to blur and grade |

**First, alone:** [the curve](#one-curve-for-every-picture), as a new mode in `post.wgsl`, checked against Blender's on a chart of greys and colours. Steps 1 to 4 are judged through it.

**Then build.** `Renderer` draws into a linear `Rgba16Float` picture and never learns the window's format. One last pass maps tones to the screen's peak, lays the interface over at paper white, and encodes. One value decides everything else: surface format, colour space, encoding, peak, and the interface's brightness. [What each platform offers](research/graphics.md#hdr-output-by-platform).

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
2. With no headroom, the HDR picture equals the standard one within 1 in 255. The standard one equals Blender's on greys within 1, and on 95% of the colour chart within 4. At a peak of 10, greys match Blender's HDR curve within 5%.
3. Ask macOS for the headroom in use before the window opens, and while it shows the patches. It should rise.
4. Look at the panel. Our white matches white in an ordinary app beside it. A camera with locked exposure, or a light meter, gives the ratio of the 4× patch to it.
