# Graphics research

What a frame costs, what the web allows, and how to draw combat and an open world. The look itself is in [../art-direction.md](../art-direction.md).

**Which parts to use.** The goal is photoreal. The findings about the engine, phones, memory, WebGL2, combat, the open world and the vocabulary all stand. These parts do not serve that goal, and the rendering plan replaces them: items 3 and 5 of the short version, [what admired games do](#what-admired-games-do), [the order of engine work](#engine-work-for-the-village-slice-in-order), [what to leave alone](#what-to-leave-alone-and-why), the split of [GPU time per pass](#gpu-time-per-pass), and the [triangle and draw counts](#what-the-scene-may-contain). Do not plan from them.

Written on 29 December 2026. The engine was read at `leptoskit/leptoskit` `18aa26937` (branch `feat/rpg-engine`). **Nothing was built or run.** Every statement about the engine comes from reading its source, and every cost comes from someone else's measurement on someone else's hardware.

Each claim carries one of these marks:

- **Source**: the linked page says it.
- **Computed**: arithmetic we did, from inputs that are shown.
- **Read**: found in the engine's source.
- **Ours**: our judgment. Test it.

## The short version

1. **Sky, haze and light come first.** They fill most of the frame, they are the cheapest work here, and the engine draws none of the first two.
2. **Fix the sun's shadows before adding anything clever.** As written, casters just outside the view stop casting, and leaves cast solid rectangles.
3. **Most of the look costs almost nothing at run time.** It is modelling, colour, baked occlusion and a small change to how light turns into shade.
4. **A mid-range phone has roughly 7 to 14 times less GPU time per frame than an M2 Max.** It needs its own resolution, textures and shadow settings from the start.
5. **Leave temporal AA, screen-space reflections, light volumes, meshlets and bindless alone for this slice.** Four-sample MSAA is already there and suits this art better.
6. **The village comes before combat.** The fight is built beside it, starting in grey, and four small decisions made now will save rework.
7. **An open world does not raise the frame budget.** It adds distance, loading and crowds, and haze pays for much of the distance.

## What admired games do

| Finding | Mark | What we take from it |
| --- | --- | --- |
| *Fable*'s new makers work from an old Lionhead line, that Fable is fairytale and not fantasy: intimate stories of ordinary people touched by magic. They say it "runs through our art style" and pair it with Britishness. [Xbox Wire](https://news.xbox.com/en-us/2026/01/22/fable-interview/) | Source | Our match for Britishness is being exactly from this coast, or exactly from Lisbon. |
| About 40% of the first *Fable*'s art was wasted. *Fable II* began with concept art and white-box mock-ups. [Kotaku on GDC 2009](https://kotaku.com/the-world-of-fable-ii-wastes-less-than-the-world-of-fab-5187183) | Source | Block out the whole village in grey before modelling one finished house. |
| *Team Fortress 2* shades from warm to cool, sends shadows "to cool, not black", raises saturation where light turns to shade, uses rims instead of dark outlines, and drops fine detail. Its two teams' worlds use opposed colours, materials and geometry. [Mitchell et al., 2007](https://www.advances.realtimerendering.com/s2007/Mitchell-IllustrativeRenderingInTF2%28Siggraph07%20Course%20Notes%29.pdf) | Source | The model for the lighting change in item 4 below, and for opposing the village and Lisbon. |
| *Firewatch* used distinct colour layers, fog for depth, strong flat silhouettes and a colour script. Its sky sets most of the frame's colour. [GDC 2015 report](https://www.thumbsticks.com/gdc-2015-the-art-of-firewatch) | Source | Sky and haze outrank every material feature. |
| *Breath of the Wild* wanted an art style "that makes it easy to lie", while still suggesting real physics. [GDC 2017 report](https://www.thumbsticks.com/gdc17-designing-zelda-breath-of-the-wild/) | Source | Stylised materials on physically based light. |
| *Ghost of Tsushima* limited foliage variety, pushed colour, raised translucency, cut texture noise, and moved everything with one wind. [Art](https://blog.playstation.com/?p=333111), [effects](https://blog.playstation.com/2021/01/12/how-stunning-visual-effects-bring-ghost-of-tsushima-to-life/) | Source | Few plant species, bright leaves against the light, one wind value for everything. |
| *Sea of Thieves* blends deep and shallow water colours by angle, sun and wave height, blurs its foam, and draws clouds as lit meshes rather than ray-marching. [SIGGRAPH 2018](https://history.siggraph.org/wp-content/uploads/2022/09/2018-Talks-Ang_The-Technical-Art-of-Sea-of-Thieves.pdf) | Source | The approach for the beach milestone. |
| *South of Midnight* gives textures and proportions a handmade-maquette quality, and holds 60 fps. [ACM SIGGRAPH](https://blog.siggraph.org/2026/04/stop-motion-southern-gothic-and-games-the-visual-language-of-south-of-midnight.html/) | Source | Handmade is an established direction. Ours has to be specific to be new. |
| *Tales of Kenzera: Zau* ties colours to feelings, such as purple for spirituality and loss, across places and clothes. [GINX](https://www.ginx.tv/en/preview-6) | Source | Colour can carry the story as well as the place. |

**Not found:** a first-hand technical account of how the original *Fable* games handled proportion, colour or lighting. Interviews quote its artists about curved, unreal shapes, but we could read those only as search extracts. Do not treat statements about "how Fable did it" as established.

## What reading the engine added

[engine-gaps.md](../engine-gaps.md) lists what is missing. These are extra findings that change our plan. All are **Read**, and none has been reproduced.

| # | Finding | Where, in `leptoskit_3d` unless a path is given | Effect |
| --- | --- | --- | --- |
| 1 | Shadow casters come from the list already culled to the camera's view | `renderer.rs`, `build_primitive`, `draw_shadow_casters` | A tree just off screen loses its shadow. Shadows pop as the camera turns. |
| 2 | Shadow pipelines have no fragment stage, so alpha-tested leaves cast their whole card | `lighting.rs` | Palms cast rectangles |
| 3 | Every cascade and spot light redraws every caster | `lighting.rs`, `renderer.rs` | Four cascades cost up to four full scenes |
| 4 | Cascades and clustered lights are added only to the PBR branch | `lighting.rs`, `forward_plus_shader_source` | Toon materials get no real shadow |
| 5 | No sky and no fog in any shader. `PhysicalSky` and `FroxelFogConfig` are CPU functions with no shader. | `gi_sky.rs`, `background.wgsl` | The background is a flat colour |
| 6 | Material samplers do not ask for anisotropic filtering | `upload.rs` | Paths blur at a low angle |
| 7 | KTX2 files using Basis Universal or any supercompression are refused, as are texture arrays | `ktx2.rs` | Needs a separate build per GPU family. No layered terrain textures. |
| 8 | Colour textures are read as linear values and converted after filtering | `upload.rs`, `shader.wgsl` | Mips and edges average in the wrong space, slightly dark |
| 9 | Normal maps read three channels | `shader.wgsl` | Two-channel BC5 normal maps would be wrong |
| 10 | GTAO looks wrong by arithmetic. With nothing nearby each slice gives 0.5, not 1; a flat wall gives 1. It has no normal input or blur, and expects single-sample depth. | `taa_ss.wgsl` | Rewrite and validate. Do not simply switch it on. |
| 11 | No alpha-to-coverage | whole crate | MSAA does not smooth leaf edges |
| 12 | MSAA targets are never marked transient, though they are discarded after use | `renderer.rs` | See the memory budget |
| 13 | Pipelines are created synchronously. wgpu 30's device offers no asynchronous call. | crate, [wgpu docs](https://docs.rs/wgpu/30.0.2/wgpu/struct.Device.html) | The first sight of a new material can stall |
| 14 | `bake_and_set_environment` is called only by tests | `renderer.rs` | Ambient light stays at the built-in studio |
| 15 | `Asset::project_decal_onto` clips a decal onto a mesh, and only a test calls it | `procedural.rs` | Marks on walls are closer than they look |
| 16 | The game physics is deterministic but has no joints | `leptoskit_game/src/physics.rs` | No ragdolls yet |
| 17 | Time can be slowed only for everything at once | `leptoskit_game/src/ecs/schedule.rs` | Hit-stop needs time per actor |

What already works and helps us, also **Read**:

- Identical static meshes merge into instanced draws.
- Occlusion maps can use a second UV set, so baked AO works today.
- Subsurface wrap, cloth sheen, clearcoat, anisotropy and a per-part rim are in the PBR path.
- Ambient light is a small set of numbers that can change every frame, on every tier including WebGL2.
- AgX, ACES, Reinhard and PBR Neutral tonemapping are all there.
- Skins use textures rather than storage buffers, so they do not depend on the `Modern` tier.

## Engine work for the village slice, in order

Size is a relative guess: S, M or L. **Costs marked "none found" mean we found no published figure to quote; they do not mean free.** Input, animation layers and the asset pipeline are needed too, but are not graphics and are not ranked here.

| # | Work | Visual gain | Cost | Exists but unused? | WebGL2 instead | Size |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Draw a retained scene to a real surface, in browser and window, with a render scale | None alone. Nothing below can be judged without it. | Saves the readback and the respawning | The renderer draws to any target; the game layer reads pixels back | Same | L |
| 2 | One "mood" that drives sun, sky with clouds, haze, ambient and exposure | **Very high.** Sky and haze are most of the frame, and this coast is always cloudy. | Sky and aerial perspective: 0.31 ms on a GTX 1080 at 720p, about 1 ms on an iPhone 6s | Yes, as CPU code only | Same look: gradient or CPU-made sky texture, and analytic fog in the material shader | M |
| 3 | Correct sun shadows | **Very high.** They ground everything and make time of day readable. | Mostly redrawn geometry; none found for phones | Cascades are in use, with the faults above | One 1024 map around the player. The disc only as a last resort. | M |
| 4 | Stylised light on PBR: compressed shade, warm turn, ground bounce, character fill | **High.** This is the painted look, and fair light on dark skin. | A few shader operations; none found | Wrap, sheen and rim exist; the rest is new | Same | S–M |
| 5 | Leaves and grass: instancing, wind, alpha-to-coverage, LOD fade | **High.** The village becomes alive. | Overdraw dominates; none found that transfers | `FoliageScatter` places plants on the CPU | Same wind; a third of the density; alpha test | M–L |
| 6 | Textures: colour space, anisotropy, two-channel normals, per-GPU KTX2 | Medium. Clean ground at low angles. | **Saves** 75–94% of texture memory, computed | The KTX2 reader works for prepared files | Same code; picks ETC2, BC or ASTC by support | M |
| 7 | Ground that blends four materials, with softened contact | **High.** It removes the "props on a plane" look. | Four to eight extra texture reads; none found | `HeightfieldTerrain` picks patches but has one material | Two layers plus vertex colour | M |
| 8 | Build every pipeline while loading, and cap how many exist | Prevents the worst visible fault, a frozen first walk | Loading time | No | Same, and more important | S–M |
| 9 | Still creek water, and wet versions of ground and walls | **High.** A creek runs past the village, and rain makes everything shine. | A few extra texture reads; none found | No | Same | S–M |
| 10 | Smoke, rain, embers and insects drawn as instanced cards | Medium to high for little work | Overdraw; keep them small | `GpuParticleSystem` simulates and never draws | Same, simulated on the CPU | S |
| 11 | Final grade: tonemap choice, small colour lookup, restrained bloom | Medium | Bloom: 1.0–1.4 ms on one mid-range tablet GPU | Bloom and tonemaps are in use; no lookup | Tonemap and grade inside the material shader, no bloom | S |
| 12 | Ambient occlusion on screen, desktop only | Medium, once baked AO is in | About 0.56 ms on an RTX 2060 at 1080p (XeGTAO High) | Yes, and it looks wrong | Baked AO and a soft blob underfoot | M |
| 13 | Surf and open sea | High, but only on the beach, which comes later | None found | No | Same with fewer waves and no depth-based foam | M |

### Why this order

**1. Surface and scene.** Every rule in the art direction is checked against a frame. Until frames reach a screen we are guessing. Render scale belongs here because it is the control that makes phones possible.

**2. Mood.** Time of day should be one piece of data, not five separate settings. Drive the sun, sky, haze, ambient and exposure from it. Start with a sky gradient, a sun disc and height fog tinted toward the sun, all matching the tables in the art direction. Move to [Hillaire's sky model](https://diglib7.eg.org/bitstream/handle/10.1111/cgf14050/v39i4pp013-022.pdf) only if the gradient falls short. The gradient also gives WebGL2 the same picture. Clouds can be painted on the sky dome and lit by the mood; ray-marched clouds are not worth their cost here.

**3. Shadows.** In the order that pays: cast from objects outside the view, test alpha for leaves, cull per cascade, then add a single-map version for WebGL2. Desktop starts at three cascades of 2048 to 80 m; phones at two of 1024 to 40 m (**Ours**).

**4. Stylised light.** Extend the PBR path instead of using toon bands. Add scene-level values for shade colour, how far light wraps, a warm tint where light turns, and a floor under shadow. Add a character fill and a sky-tinted rim. This stays general: any LeptosKit app can use it.

**5. Leaves.** Wind comes from one shared direction, strength and gust texture, and moves vertices in the vertex shader. Preserve alpha coverage in mips, or distant trees fade away ([Castaño](http://www.ludicon.com/castano/blog/articles/computing-alpha-mipmaps/)). Trees beyond about 60 m become impostors; Epic uses upper-hemisphere impostors with 12 × 12 frames at 2048 for *Fortnite*'s trees ([Epic](https://dev.epicgames.com/documentation/unreal-engine/impostor-baker-plugin-in-unreal-engine)). The slice may be small enough to need none.

**6. Textures.** Build two texture sets in the asset pipeline, BC7 for desktop and ASTC for phones, and let the server compress them. That needs no new engine code beyond the fixes. Add a Basis Universal transcoder only if the download budget fails.

**7. Ground.** The village's identity is its red earth, and the ground fills the lower third of the frame. Blend by painted weights plus height, so dust gathers in cracks. Fade the bottom 10–20 cm of walls and posts toward the ground's colour. The second part can be done with vertex colour today.

**8 and 9. Pipelines, then the creek.** Creek water needs no simulation: a dark brown base, the sky's colour at low angles, two slow normal maps, and a soft edge at the mud. Wetness is one value that darkens a surface and lowers its roughness.

On pipelines, a [Firefox bug](https://bugzilla.mozilla.org/show_bug.cgi?id=2083378) measured 120 pipelines at about 12–13 seconds cold on an RTX 3090, with no cache kept between visits. Chrome took about a third of a second once cached. **Source.** So a player's first walk through the village could freeze unless everything is built behind the loading screen.

### What to leave alone, and why

| Feature | Reason |
| --- | --- |
| Temporal AA | Needs motion vectors and jitter that are not connected, and it blurs. 4× MSAA is in place, and Arm calls it "not expensive" on its GPUs. |
| Screen-space reflections | Nothing in the village is a mirror |
| Irradiance volume, froxel fog | Sky ambient plus a ground bounce colour covers an outdoor scene. Reconsider for interiors in Lisbon. |
| Meshlets, bindless, visibility buffer | They solve scenes far larger than a village, and none works on WebGL2 |
| Ink outlines and toon bands | They fight the painted, soft look, and toon gets no real shadows |

## Technique costs

Costs do not transfer cleanly between GPUs. Use them to rank techniques, not to add up a frame.

| Technique | Desktop | Phone | What we do |
| --- | --- | --- | --- |
| Sun shadows | None found that compares | None found that we trust | Three cascades on desktop, two on phones |
| Ambient and bounce | A few operations from existing data | Same | Sky, horizon and ground colours per mood; AO baked per model |
| Sky and aerial perspective | 0.31 ms, GTX 1080, 1280×720 ([Hillaire](https://diglib7.eg.org/bitstream/handle/10.1111/cgf14050/v39i4pp013-022.pdf)) | About 1 ms, iPhone 6s, same paper | Gradient and height fog first |
| Screen AO | 0.56 ms, RTX 2060, 1080p, High ([XeGTAO](https://github.com/GameTechDev/XeGTAO)) | About 7 ms on a Pixel 4a at half render scale, one developer's test ([Bloom Engine](https://github.com/Bloom-Engine/engine/pull/194)) | Desktop only, late |
| Anti-aliasing | Memory more than time; see budgets | 4× MSAA "not expensive", no more than 4× ([Arm](https://documentation-service.arm.com/static/67a62b17091bfc3e0a947695)) | 4× MSAA everywhere |
| Bloom | None found | 1.0–1.4 ms on a mid-range tablet ([measurement](https://github.com/artembobkin/ImmersiveMapAndroid/issues/8)) | Low strength; off on weak phones |
| Tonemap and grade | None found; one full-screen read | Same | Compare AgX with PBR Neutral on a sunset and on all four family faces. Neutral aims to keep product colours true ([Khronos](https://www.khronos.org/news/press/khronos-pbr-neutral-tone-mapper-released-for-true-to-life-color-rendering-of-3d-products)), which is not the same as a good sunset. |
| Skin | Separable scattering: 1.05 ms on a GTX 580 at 1080p ([Jimenez et al.](https://graphics.unizar.es/papers/s4_techreport12.pdf)) | None found | No blur pass. Use the engine's wrap term lightly, and put the effort into roughness and reflections. |
| Hair | None found | None found | Sculpted masses with an anisotropic highlight; cards only at edges |
| Cloth | Sheen exists; none found | Same | Sheen on wool and cotton. Move it with bones and wind, without simulation. |
| Leaves and grass | None found that transfers | None found | Few species, few layers of overlap |
| Ground blending | Extra texture reads | Same | Four layers, two on weak phones |
| Water | None found | None found | Creek now, surf later. Colour by angle and depth, two scrolling normals, foam at the shore. |
| Faces | Morphs exist in the engine | Same | Blend shapes on the head mesh only |
| Contact shadows | None found | None found | Baked AO, ground fade and a soft blob under feet |
| Particles | Overdraw | Overdraw | Under 200 cards on phones, 1,000 on desktop, blood drops and smoke included (**Ours**) |

Dark skin has its own section in the [art direction](../art-direction.md#lighting-people). One more source matters to engineers: the [2026 study](https://arxiv.org/abs/2604.02055) cites work showing that subsurface scattering tuned on lighter skin makes darker skin too light. So scattering strength must be per character.

## Budgets

### The two targets

| | Desktop | Phone | Where it comes from |
| --- | --- | --- | --- |
| Named device | MacBook Pro, M2 Max | Pixel 9a or iPhone 16e. Floor: Galaxy A56. | **Ours**; "mid-range" has to mean something |
| Frame | 60 fps, 16.7 ms | 30 fps, 33.3 ms | The plan |
| GPU time we may use | 12 ms | 22 ms | Phone: [Unity](https://unity.com/how-to/best-practices-for-profiling-game-performance) advises 65% of the frame to stay cool. Desktop: **Ours**, leaving room for the browser. |
| CPU time | 6 ms | 10 ms | **Ours** |
| Internal resolution | 2560×1440 | About 1280×720 equivalent; 960×540 on the floor device | Below |

**How far apart are they?** In 3DMark Wild Life Extreme Unlimited an [M2 Max MacBook Pro](https://benchmarks.ul.com/hardware/tablet/MacBook+Pro+16%E2%80%9D+(M2+Max,+2023)+review) scores 25,083. A [Pixel 9a scores 2,634 and an iPhone 16e 2,644](https://www.tomsguide.com/phones/google-pixel-phones/google-pixel-9a-performance-tested-heres-how-it-compares-to-the-best-cheap-phones), and a [Galaxy A56 1,383](https://benchmarks.ul.com/hardware/phone/Samsung+Galaxy+A56+review). That is 9.5 and 18 times less. After allowing for the longer frame, a phone can do about **7 times** (Pixel 9a) to **14 times** (A56) less work per frame. **Computed.**

720p has a quarter of 1440p's pixels, so on a Pixel 9a each pixel must still cost a bit over half as much, and on an A56 under a third. This is one native benchmark, not a browser. It is good enough to say that phones need their own settings, and no more.

### GPU time per pass

**Ours**, as a starting split to be replaced by measurements. The engine has GPU timers on native builds only.

| Pass | Desktop, ms | Phone, ms |
| --- | --- | --- |
| Sun shadows | 1.8 | 2.8 |
| Buildings, props, ground | 3.0 | 6.8 |
| Characters | 1.5 | 2.8 |
| Leaves and grass | 1.7 | 2.8 |
| Sky and haze | 0.5 | 0.8 |
| Particles and water | 0.5 | 1.0 |
| Ambient occlusion | 0.7 | 0 |
| Bloom, grade, interface | 0.8 | 2.0 |
| Held back for fights | 1.5 | 3.0 |
| **Total** | **12.0** | **22.0** |

### What the scene may contain

| | Desktop | Phone | Where it comes from |
| --- | --- | --- | --- |
| Draw calls, shadows included | 1,000 | 300 | [Arm](https://documentation-service.arm.com/static/67a62b17091bfc3e0a947695) advises under 500 on OpenGL ES and under 1,000 on Vulkan. We found no authoritative WebGPU limit, so phones get a margin. |
| Triangles sent, shadows included | 1.2 million | 200,000 | Google's *Armies* demo draws about [210,000 at 30 fps](https://developer.android.com/games/optimize/geometry). Desktop is **Ours**. |
| Smallest useful triangle | 10 pixels in area | 10 pixels in area | Same Google page. At 720p that is about 92,000 visible triangles in total, **computed**. |
| Pipelines | 40 | 40 | **Ours**. The Firefox case above suffered with 120. |
| Lights with shadows | Sun and 1 fire | Sun | **Ours** |
| Shadow maps | 3 × 2048 (48 MB) | 2 × 1024 (8 MB) | **Computed** at 32-bit depth |

### Characters and props

All **Ours**, except the halving. Google's page above recommends about 50% fewer triangles per LOD.

| Asset | LOD0 | LOD1 | LOD2 | LOD3 | Materials | Bones |
| --- | --- | --- | --- | --- | --- | --- |
| Hero and speaking cast | 18,000 | 9,000 | 4,500 | 2,000 | 2 | 75, at most 4 per vertex |
| Villager | 9,000 | 4,500 | 2,000 | 900 | 1 | 55 |
| House | 8,000 | 4,000 | 1,500 | 400 | 2, shared | — |
| Tree | 5,000 | 2,500 | 1,000 | Impostor | 2, shared | — |
| Prop held or examined | 2,500 | 1,000 | 300 | — | 1, shared | — |
| Prop in the background | 500 | 200 | — | — | 1, shared | — |

Phones start one LOD lower. Four bones per vertex is the engine's normal vertex format (**Read**).

One published guide gives 5,000–8,000 triangles for a mobile shooter's main character ([Azur Games](https://azurgames.com/blog/optimizing-midcore-games-balancing-high-quality-graphics-and-performance-polygon-management), read as a search extract). Our phone LOD1 is close to that.

### Texel density

**Computed** for a 50° vertical field of view. At distance *d* metres, a screen *h* pixels high shows *h* ÷ (2 *d* tan 25°) pixels per metre.

| Distance | 1440p | 720p | So we use |
| --- | --- | --- | --- |
| 1 m, talking | 1,544 px/m | 772 px/m | Faces: 1,536 texels/m |
| 3 m, walking past | 515 px/m | 257 px/m | World and clothes: 512 texels/m |
| 10 m | 154 px/m | 77 px/m | Roofs, canopies, distant ground: 256 texels/m |

Phones drop the top mip, which halves each number and still matches their screens.

### Memory

| | Desktop | Phone | Where it comes from |
| --- | --- | --- | --- |
| Everything in the tab | 1.5 GB | 450 MB | No limit is published for iOS. WebKit engineers describe pages killed near the memory left, with [1.3 GB as an example](https://bugs.webkit.org/show_bug.cgi?id=269937), and [texture-heavy pages reload in a loop](https://bugs.webkit.org/show_bug.cgi?id=300782). Ours is a cautious guess. |
| Textures | 400 MB | 120 MB | **Ours**. About fifty 2K maps in ASTC 6×6. In the open world this is a pool that tiles pass through. |
| Render targets | 220 MB, or 52 MB if transient | 55 MB, or 13 MB | **Computed**, below |
| Meshes and animation | 150 MB | 40 MB | **Ours** |

One 2048×2048 map with mips takes 21.3 MiB uncompressed, 5.3 in BC7 or ASTC 4×4, 2.4 in ASTC 6×6 and 1.3 in ASTC 8×8 (**computed**). Khronos shows one sample model falling from 96 MB to 21 MB on the GPU ([artist guide](https://github.com/KhronosGroup/3D-Formats-Guidelines/blob/main/KTXArtistGuide.md)). **An uncompressed texture is a bug.**

Render targets: 4× MSAA colour at 16-bit float and depth take 48 bytes per pixel, and the resolved image, bloom chain and output about 15 more. The MSAA pair is discarded each frame, so marking it `TRANSIENT_ATTACHMENT` can avoid storing it at all on tile-based GPUs. [Chrome 146](https://developer.chrome.com/blog/new-in-webgpu-146) and [wgpu 30](https://docs.rs/wgpu/30.0.2/wgpu/struct.TextureUsages.html) both support it. It is a small change with a large saving on Apple and phone GPUs, so do it with item 1.

### Download before play

| | Desktop | Mobile web |
| --- | --- | --- |
| Budget | 40 MB | **20 MB**, down from 25 |

[CrazyGames](https://docs.crazygames.com/requirements/technical/) allows 50 MB, and 20 MB for its mobile home page. [Poki](https://developers.poki.com/guide/web-game-engines) advises 5 MB, with 8 MB in total, and [says](https://sdk.poki.com/new-requirements) players leave after about 10 seconds. The plan's 25 MB misses the mobile bar, so we lowered it. These numbers show what web players put up with. **They are not places we can publish:** CrazyGames requires [PEGI 12](https://docs.crazygames.com/requirements/gameplay/), and Poki rules out [open wounds and visible body fluids](https://sdk.poki.com/poki-quality-guidelines). An 18+ game needs its own site and an age check.

A starting split of the 20 MB, **Ours**: code 4, characters 4, models 3, textures 6, sound and voice 3. Show the elder's court first and load the rest while the player looks around.

- Compress meshes with meshopt: two to four times smaller than quantised vertices, and 1–1.2 bytes per triangle for indices ([meshoptimizer](https://github.com/zeux/meshoptimizer)).
- Send WebAssembly and textures with Brotli.

### Who gets WebGL2

WebGPU reaches 86.7% of users fully and 1.7% partly, by [caniuse's estimate for November 2026](https://caniuse.com/webgpu). Safari on iOS 26 and Chrome on Android have it; Firefox on Android does not. So WebGL2 serves about one visitor in eight. It should look like the same place with fewer leaves and simpler shadows, but it must not set the design.

WebGL2 has no compute shaders or storage buffers ([wgpu limits](https://docs.rs/wgpu-types/latest/src/wgpu_types/limits.rs.html)). Anything that makes the look, which is items 2, 3, 4, 7 and 9, therefore needs a version that uses neither.

## Combat

The game is for adults and has bows and spears, then guns and cannons, with fist fighting and rolling throughout. How blood and wounds should look is in the [art direction](../art-direction.md#violence). This is how to draw them.

### What the sources say

- *Ghost of Tsushima* adds blood to a character near each strike, throws thousands of droplets and strings that land on nearby surfaces, and clouds the water ([PlayStation Blog](https://blog.playstation.com/2021/01/12/how-stunning-visual-effects-bring-ghost-of-tsushima-to-life/)). It treats mud the same way. **Source.**
- *Left 4 Dead 2* cut wounds with ellipsoids in the character's rest pose and showed a separate wound model inside. Each wound used 13% of the memory of the first game's method, for about 15 vertex and 7 pixel instructions, with two wounds at a time ([Valve, GDC 2010](https://es.slideshare.net/alexvlachos/gdc-2010-left4dead2-wounds)). We read this as a search extract; the slides themselves would not open.
- *Dead Island 2* gives zombies skin with real thickness over shared inner organs, according to its developers' interviews. We found no technical paper. It is more gore than we need.
- Painting hits into a texture through the character's UVs works at small sizes: one open project uses [64×64 masks](https://github.com/zulubo/SkinGore). **Source.**
- The Unreal version of that idea cost "several milliseconds" of spikes per hit, because it drew each hit twice, once to find positions ([Looman](https://tomlooman.com/unreal-engine-render-character-wounds/)). **Source.** Our vertex data already holds the rest pose, so one small draw is enough. **Ours.**
- *The Last of Us Part II* leaned on a tight camera, shake and geometric blood. *God of War* (2018) pulled the camera back, cut the shake and used hit-stop ([developers, PlayStation Blog](https://blog.playstation.com/2022/10/04/game-developers-explain-what-makes-god-of-war-2018s-combat-tick/)). **Source.** We follow the second, because our fights have several enemies.
- **Not found:** how *Red Dead Redemption 2* or *The Witcher 3* draw blood and wounds, and any phone timing for these effects.

### Techniques and cost

No published timings transfer to our engine. Costs below are counts we can compute, not milliseconds.

| Effect | How | Desktop | Phone | In the engine | WebGL2 |
| --- | --- | --- | --- | --- | --- |
| **Blood, dirt and wetness on characters** | A small mask in the character's second UV set. Each hit is one draw into it. The material reads it for colour, roughness and wound depth. | 256×256 tiles in one atlas, 32 people: 11 MB, one extra texture read | 128×128, 16 people: 1.4 MB | New. The second UV set is supported and also serves baked AO. Adults only; children get wet and dirt, never blood. | Same; it needs no compute |
| **Blood on ground** | One "stain map" that follows the player. The ground reads it for blood, soot, wet and trampled earth. | 1024×1024 over 64 m, about 6 cm per texel, 4 MB | 512×512 over 48 m, 1 MB | New; belongs with ground blending | Same |
| **Blood, arrows and holes on walls** | Small meshes clipped to the wall, sharing one texture | 128 marks | 32 marks | `Asset::project_decal_onto` does this on the CPU, and only a test calls it | Same |
| **Blood in the air** | Two or three ribbons per hit and 20–60 drops, each leaving a mark | 600 drops | 120 drops | None draws. See village item 10. | Same, on the CPU |
| **Wounds** | The mask darkens and dents through the normal. Deep wounds use a prepared wound mesh behind a hole cut by an ellipsoid. | 2 deep wounds per person | 1 | New | Mask only |
| **Lost limbs** | Characters are built in parts with hidden caps at neck, elbow, shoulder, knee and hip. Hide the part, show the cap, drop a loose limb. Never slice at run time. | 4 loose limbs | 2 | `SetPartVisible` can hide a named part today | Same |
| **Ragdolls** | Animation first, then physics takes over, settles and freezes. For show only; the simulation decides who died. | 6 at once, 14 bones each | 2, 10 bones | `physics.rs` is deterministic but has **no joints** | Same, on the CPU |
| **Muzzle flash** | One bright card for 30–60 ms and a short light with no shadow | Clustered light | Same, or card only | Clustered lights exist | Card only |
| **Powder smoke** | Large soft cards lit from six directions, using [two baked textures](https://unity.com/blog/engine-platform/realistic-smoke-with-6-way-lighting-in-vfx-graph), drawn at half resolution, moved by the shared wind | 200 cards | 60 cards | New | Same, with one baked light direction |
| **Cannon strike** | Flash, dirt column, prepared debris, dust ring, scar on the stain map | 60 pieces | 20 pieces | New | Same |
| **Hit-stop** | Pause the two actors, not the world. Counted in simulation ticks, so replays match. | Free | Free | `Time::time_scale` slows everything at once | Same |
| **Camera** | Distance, framing, a small push on heavy hits | Free | Free | None | Same |

**Smoke is the one that can break the frame.** Smoke over half the screen, eight layers deep at 720p, shades 3.7 million pixels, four times the whole screen. At half resolution it is 0.9 million (**computed**). In NVIDIA's test, half resolution raised 25 fps to 46 with 47 million particle pixels, on hardware from 2007 ([GPU Gems 3](https://developer.nvidia.com/gpugems/gpugems3/part-iv-image-effects/chapter-23-high-speed-screen-particles), **source**).

**Ragdoll physics.** Either add joints to the engine's own solver or use [Rapier](https://rapier.rs/docs/user_guides/rust/determinism/), which has joints and an option for identical results on every machine. Because ragdolls are only for show, that option is not required. Start with death animations and foot placement, and add physics when they look repetitive.

### Combat work, in order

| # | Work | Visual gain | Size | Depends on |
| --- | --- | --- | --- | --- |
| C1 | Layered animation, reactions, and time per actor | **Very high.** A hit is mostly pose and timing. | M–L | Needed by the village too |
| C2 | Drops, ribbons and landing marks | **High** | S–M | Village item 10 |
| C3 | Character mask for blood, dirt and wet | **High**, for mud and rain as well | M | Second UV set on every character |
| C4 | Stain map on the ground | High | S | Village item 7 |
| C5 | Half-resolution lit smoke and flashes | **Very high** in the gun years | M | Village item 1 |
| C6 | Instanced skinned crowds | High for battles | M–L | Character LODs |
| C7 | Prepared cuts, caps and wound meshes | Medium; rare moments | M | C3 |
| C8 | Ragdolls | Medium | M–L | C1 |
| C9 | Cannon debris and scars | High, but late in the story | S–M | C2, C4, C5 |

### Where combat stands against the village

**The village comes first, and the fight is built beside it.** The [plan](../plan.md#milestones) now says the same, as milestone 3. We looked for a reason to put combat first and found none:

- A fight uses everything the village needs: a surface, light, shadows, skinned animation, wind and ground. No combat item can be judged before those work.
- The village sets the calm that makes violence shocking.
- The prologue's hero is a child, and no gore is done to a child or by one.

**Start the fight in grey.** Two plain figures, one spear, one roll, hit-stop and camera, with no art and no blood. Whether fighting feels good is the largest untested risk, and finding out needs only village item 1 and C1. Add blood when it is already fun without it.

**Four cheap decisions now save rework later:**

1. Every character gets a clean second UV set. It serves baked AO now, and wet, dirt and blood later.
2. Adults who may fight are modelled with loops where cuts would go. Everyone shares one skeleton.
3. The ground material keeps a slot for the stain map.
4. The simulation clock can pause one actor.

## Open world

An open world does not make the frame budget larger. **The same number of triangles, draws and megabytes must now change as the player moves.** What it adds is distance, loading and crowds.

### Distance

| Range | What is there | Desktop | Phone |
| --- | --- | --- | --- |
| Near | Full models, leaves, all shadows | 0–60 m | 0–35 m |
| Middle | Lower LODs, fewer leaves | 60–200 m | 35–100 m |
| Far | Merged buildings, impostor trees | 200–1,000 m | 100–500 m |
| Horizon | Ground, coast and landmarks only | To 6 km | To 3 km |

All **Ours**. Haze pays for much of this. With golden hour's 2 km visibility, an object 1 km away has lost 86% of its contrast (**computed**). Lisbon's clear air is harder: at 20 km visibility it has lost 18%. So Lisbon needs walls and turns that block long views. The Nigerian coast helps in another way: rainforest closes the view on land, so long distances appear only along creeks and on the beach. The forest wall can be a few layers of cards.

The engine has a terrain patch picker that nothing calls, and no LODs for models (**read**). *The Witcher 3* used five nested levels of terrain detail around the player, by a copy of its [GDC slides](https://es.scribd.com/document/369764097/Gollent-Marcin-Landscape-Creation-And) that we saw only as a search extract.

### Loading

- **Tiles of 128 m**, loaded in a square around the player. Running at 6 m/s meets a new row about every 21 s; a boat or horse at 12 m/s, every 11 s.
- A row is about four tiles. **At 4 MB per tile on desktop that needs 12 Mbit/s at top speed; at 1.5 MB on phones, 4.5 Mbit/s** (**computed**). Those are the tile budgets.
- Load ground and landmarks first, then buildings, then props and leaves. The player must never fall through the world or see a hole on the horizon.
- Slow or missing network: keep the ground, thicken the haze, and hold the player with the world rather than a spinner.
- **Keep tiles on the device.** Safari allows a site up to 60% of the disk ([WebKit](https://webkit.org/blog/14403/updates-to-storage-policy/)), but stored data is best-effort by default and can be removed ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria)). Aim for at most 1 GB, and treat it as a cache.
- Uploading to the GPU costs frame time. Allow 1 ms per frame on desktop and 2 on phones, and spread each tile over many frames.
- New areas must not create new pipelines. The cap of 40 covers the whole world.

### Crowds and fights

*Assassin's Creed Unity* put 10,000 people on screen with a limit of [40 full AIs and 120 high-resolution models](https://www.gdcvault.com/play/1022141/Massive-Crowd-on-Assassin-s). A [report from the talk](https://game.watch.impress.co.jp/docs/news/20150307_691715.html) gives its simplest people, used beyond 40 m, about 2,000 polygons and 11 bones. **Source.** The lesson is to have very few real people and many cheap ones, and to swap them unseen.

| In a fight | Desktop | Phone |
| --- | --- | --- |
| Fighters who can hit the player | 8 | 4 |
| Others with full animation | 24 | 8 |
| Distant figures, few bones | 100 | 24 |
| Triangles for people, before shadows | 342,000 | 74,000 |
| Who casts a sun shadow | Nearest 32 | Nearest 4 |

Counts are **ours**; triangles are **computed** from the LOD table. Phones start at LOD1 and use LOD2 for the second group. Skinned models do not draw as instances today (**read**), so each person costs at least one draw, plus one for every shadow map they appear in.

**A fight needs its own time.** Keep 1.5 ms of GPU time free on desktop and 3 ms on phones while exploring. If a fight still runs over, lower the render scale before removing anything that tells the player what is about to hit them.

## Corrections to the plan

| Target | Before | Now | Why |
| --- | --- | --- | --- |
| Mobile download | 25 MB | 20 MB | The only published mobile bar we found |
| Phone | "Mid-range" | Pixel 9a or iPhone 16e, with a Galaxy A56 as the floor | These devices differ by a factor of two |
| Phone resolution | Not stated | About 1280×720 internal | Sized from the benchmark gap above |
| Phone GPU time | Not stated | 22 ms of 33 | Heat, from Unity |
| Pipelines and memory | Not stated | 40, and the table above | First-visit stalls and killed tabs |

60 fps at 1440p on an M2 Max stands. We found nothing against it, and nothing that proves it either.

## Vocabulary

Use these words the same way everywhere.

**Shape**

- **Silhouette**: the outline against the background. It is what players recognise first, at any size.
- **Primary, secondary, tertiary forms**: the big mass, the parts, the small detail. We spend effort in that order.
- **Blockout (white box)**: the scene in plain grey shapes at true scale. It proves layout, scale and camera before art begins.
- **Value**: how light or dark something is, without colour. A **value check** views the frame in greyscale; if it does not read there, colour will not save it.
- **Shape language**: the shapes that repeat to give a place its character. Ours are the band and the grid.

**Mesh**

- **Topology**: how vertices, edges and faces are arranged. It decides how a surface bends and shades.
- **Edge flow (edge loops)**: edges that follow the form, such as rings round eyes, mouth, elbows and knees. Without them faces and joints crease badly.
- **N-gon, quad, triangle**: a face with five or more sides, four, or three. Model in quads; the GPU draws triangles.
- **Pole**: a vertex where other than four edges meet. Keep it off joints and mouths.
- **Bevel and weighted normals**: a small rounded edge, and normals set so that large faces shade flat. Together they give soft, hand-worn edges cheaply.
- **Hard and soft edges (smoothing)**: whether normals split at an edge. Every hard edge needs a UV seam when baking.
- **Manifold (watertight)**: no holes, no inner faces. Needed for clean baking and shadows.
- **Pivot**: the point an object turns around. Ours sits at the base, on the ground.
- **LOD (level of detail)**: simpler copies used further away. They stop triangles shrinking below 10 pixels.
- **Impostor**: a flat card holding pictures of an object from many angles. For distant trees.
- **Kit (modular set)**: parts that snap to a shared measure. A few parts make many houses.
- **Instancing**: drawing many copies of one mesh in one call. It works only when mesh and material are shared.

**Textures**

- **UV, UV island, seam**: the flattened surface, one connected piece of it, and the cut between pieces.
- **Texel density**: texture pixels per metre of surface. Mixed densities make neighbouring objects look as if they came from different games.
- **Tiling texture**: repeats without a visible edge. For ground, plaster and thatch.
- **Trim sheet**: one texture of strips, such as edges, bands and mouldings, shared by many models. It suits our bands exactly.
- **Unique texture**: painted for one object. Only for faces, key cloth and story items.
- **Atlas**: several objects' textures on one sheet, so that they share a draw call.
- **Decal**: a small overlay such as a stain or crack. It breaks up repetition.
- **Mipmap**: smaller copies of a texture for distance. Without them surfaces shimmer.
- **Anisotropic filtering**: sharper sampling of surfaces seen at a low angle, such as paths.
- **Alpha test, blend, coverage**: cut-out, see-through, and MSAA-smoothed cut-out. Leaves use coverage, never blend.

**Materials**

- **PBR (physically based rendering)**: materials described by measurable properties, so that they look right in any light. It lets one asset work at four times of day.
- **Base colour (albedo)**: the colour with no light in it. Painted-in shadows would contradict our moving sun.
- **Roughness**: how blurred reflections are. It separates burnished earth, dusty earth, skin and cloth.
- **Metallic**: metal or not; almost always 0 or 1.
- **Normal map**: false surface tilt for detail too small to model. Ours is OpenGL style, green up, as glTF requires.
- **ORM map**: occlusion, roughness and metallic packed in red, green and blue. One texture instead of three.
- **Baking**: computing detail from a dense model, or its occlusion, into a texture or vertex colours.
- **Ambient occlusion (AO)**: how much a point is hidden from the sky. It gives us grounding at no run-time cost.
- **Subsurface scattering**: light that enters, spreads and leaves, as in skin and leaves.
- **Sheen**: the soft glow at grazing angles on cotton and wool.
- **Fresnel and rim**: surfaces reflect more at grazing angles; a rim exaggerates that to separate a character from the background.

**Characters**

- **Rig, bone (joint)**: the skeleton that moves a mesh.
- **Skinning and weight painting**: binding vertices to bones, and painting how much each bone pulls. We allow four bones per vertex.
- **Blend shape (morph target)**: a stored variation of a mesh, such as a smile, mixed in by amount. For faces and speech.
- **Viseme**: the mouth shape for a group of speech sounds. It connects voice lines to blend shapes.
- **Retargeting**: moving animation from one skeleton to another. Shared bone names and rest pose let the village share animation.
- **Rest pose (bind pose)**: the pose in which weights are painted. Ours is an A-pose, which keeps shoulders natural.
- **Root motion**: movement stored in the animation rather than in code. We keep movement in the simulation, because it is deterministic.
- **IK (inverse kinematics)**: placing hands or feet and solving the joints. For feet on slopes and hands on objects.
- **Secondary motion**: cloth, hair and jewellery following the body. It makes movement look alive.

**Combat**

- **Hit-stop**: a very short pause of attacker and target on contact. It gives a hit weight.
- **Hit reaction**: the pose a body snaps into when struck. It says more than blood does.
- **Blood mask**: a small texture per character that records where they are bloody, dirty or wet.
- **Stain map**: the same idea for the ground around the player.
- **Gore cap**: a hidden surface that closes a limb where it is cut.
- **Ragdoll**: a body moved by physics instead of animation.
- **Flipbook**: an animation stored as frames in one texture, used for smoke and fire.
- **Six-way lighting**: smoke textures that store how it looks lit from six sides, so that it matches any sun.

**The open world**

- **Streaming, tile**: loading and dropping the world in squares as the player moves.
- **HLOD (hierarchical LOD)**: a whole group of buildings merged into one simple model for distance.
- **Render scale (dynamic resolution)**: drawing the 3D scene at fewer pixels than the screen, and changing that with load.

**The frame**

- **Key, fill, rim, bounce**: the main light, the light that opens shadows, the edge light, and light returned from surfaces. Our bounce comes from red earth.
- **Exposure, tonemapping, grading**: how bright the image is, how a wide range of light is fitted to a screen, and the final colour adjustment. In that order.
- **Aerial perspective**: distant things turn paler and take the sky's colour. It is our main tool for depth.
- **Draw call, overdraw**: one request to draw something, and drawing the same pixel more than once. The first limits the CPU; the second limits phones.
- **Culling**: skipping what cannot be seen.
- **Pipeline (shader compile) stall**: a freeze while the GPU driver prepares a new material.
- **Cascade**: one of several shadow maps, each covering a longer range at lower detail.
- **Shadow acne and peter-panning**: speckled shadows from too little bias, and shadows detached from feet from too much.

## What we do not know

- **Nothing here was measured on our engine.** The first real frame may reorder the list.
- **Phone costs are the weakest part.** We found no trustworthy published timing for shadows, leaves, hair, cloth or water on a current phone, and no costs measured in a browser.
- **WebGPU draw-call limits.** Chrome's guidance recommends render bundles and indirect draws ([Chrome](https://developer.chrome.com/docs/modern-web-guidance/guides/performance/large-scene-rendering)) but gives no ceiling.
- **iOS tab memory.** Apple publishes no figure.
- **The original *Fable* games' methods.** See above.
- **Everyday houses on the Nigerian coast before the 19th century.** Evidence is good for Benin's court, fair for Yoruba courtyards and cloth, and poor for the Ijaw delta, where we found only general websites. It needs a person who knows the place, not more searching.
- **Measured colours for this coast.** We found no source for the colour of mangrove mud, creek water or beach sand. Those hex values are our guesses; calibrate them on dated, located photographs.
- **Whether our fighting feels good.** No document can answer that. The grey-box fight can.
- **How *Red Dead Redemption 2* and *The Witcher 3* handle blood, wounds and streaming budgets.** We found no technical account of the first and only extracts for the second.
- **Blood colours by hex.** Our values follow the direction of the bloodstain study, but no source gave us colours to copy.
- **Sources we could not open:** Sucker Punch's lighting slides (over our size limit), Ben Golus on alpha-to-coverage, Arm's blog on mobile effects, and several magazine features on *Fable*. The *Soul*, *Insecure*, *Team Fortress 2*, Hillaire and Arm documents were read directly.

No page we fetched asked us to identify anyone. Chrome's guidance describes itself as written for coding agents; we used it as information only.
