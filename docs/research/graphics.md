# Graphics research

What the web allows, how far a phone is from a computer, and how to draw combat and an open world. The look is in [../art-direction.md](../art-direction.md). **The frame we are building, its budgets and the order of the work are in [realism.md](realism.md)**, which replaced several sections of this page.

Written on 29 December 2026. The engine was read at `leptoskit/leptoskit` `18aa26937` (branch `feat/rpg-engine`). **Our engine was not built or run.** Every statement about it comes from reading its source. Every cost comes from someone else's measurement, nearly always on other hardware.

Each claim carries one of these marks:

- **Source**: the linked page says it.
- **Computed**: arithmetic we did, from inputs that are shown.
- **Read**: found in the engine's source.
- **Ours**: our judgment. Test it.

## The short version

1. **Sky, haze and light come first.** They fill most of the frame, and the engine draws none of the first two.
2. **Fix the sun's shadows before adding anything clever.** As written, casters just outside the view stop casting, and leaves cast solid rectangles.
3. **A mid-range phone has roughly 7 to 14 times less GPU time per frame than an M2 Max.** It needs its own resolution, textures and shadow settings from the start.
4. **The village comes before combat.** The fight is built beside it, starting in grey, and four small decisions made now will save rework.
5. **An open world does not raise the frame budget.** It adds distance, loading and crowds, and haze pays for much of the distance.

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
| 12 | MSAA targets were never marked transient, though they are discarded after use | `renderer.rs` | Fixed at `c6246ff20` |
| 13 | Pipelines are created synchronously. wgpu 30's device offers no asynchronous call. | crate, [wgpu docs](https://docs.rs/wgpu/30.0.2/wgpu/struct.Device.html) | The first sight of a new material can stall |
| 14 | `bake_and_set_environment` is called only by tests | `renderer.rs` | Ambient light stays at the built-in studio |
| 15 | `Asset::project_decal_onto` clips a decal onto a mesh, and only a test calls it | `procedural.rs` | Marks on walls are closer than they look |
| 16 | The game physics has no joints. It gives the same result twice on one machine, but [not natively and in WebAssembly](../physical-world.md#1-what-there-is-today) | `leptoskit_game/src/physics.rs` | No ragdolls yet |
| 17 | Time can be slowed only for everything at once | `leptoskit_game/src/ecs/schedule.rs` | Hit-stop needs time per actor |

What already works and helps us, also **Read**:

- Identical static meshes merge into instanced draws.
- Occlusion maps can use a second UV set, so baked AO works today.
- Subsurface wrap, cloth sheen, clearcoat, anisotropy and a per-part rim are in the PBR path.
- Ambient light is a small set of numbers that can change every frame, on every tier including WebGL2.
- AgX, ACES, Reinhard and PBR Neutral tonemapping are all there.
- Skins use textures rather than storage buffers, so they do not depend on the `Modern` tier.

## Technique costs

Costs do not transfer cleanly between GPUs. Use them to rank techniques.

### How to time a pass

**We have timed none of the planned passes.** The author of the engine's real-time window measured a simple scene at 2560×1440 on the M2 Max: 0.6 to 0.9 ms of CPU time, and 1.7 to 5.9 ms of GPU time *for the same frame*. The likely reason is that macOS slows a GPU that is not busy. So a frame paced at 60 Hz shows whether we miss frames, not what a pass costs.

1. **Keep the GPU busy.** No vsync, several hundred frames, and divide the time by the frames.
2. **Compare within one run.** Switch the pass on and off in turn, and report the median difference and the slowest tenth.
3. **Carry a ruler.** Time one small fixed shader in every frame. When it drifts more than 5%, the GPU changed speed or was shared: drop that sample.
4. **For a figure we publish,** record in Instruments with a fixed [GPU performance state](https://developer.apple.com/videos/play/wwdc2021/10157/), with other work on the machine stopped.
5. **Separately,** play one paced minute and count the late frames.

Give the machine, resolution, scene, build and what else was running.

### Published, on other machines

| Technique | Cost | Source |
| --- | --- | --- |
| Sky and aerial perspective | 0.31 ms, GTX 1080, 720p. About 1 ms, iPhone 6s | [Hillaire](https://diglib7.eg.org/bitstream/handle/10.1111/cgf14050/v39i4pp013-022.pdf) |
| Ambient occlusion | 0.56 ms, RTX 2060, 1080p, High. About 7 ms on a Pixel 4a at half scale, one developer's test | [XeGTAO](https://github.com/GameTechDev/XeGTAO), [Bloom Engine](https://github.com/Bloom-Engine/engine/pull/194) |
| Upscaling to 1440p from 960p | 0.9 ms, RX 6700 XT. 1.1 ms, RX 5700 XT | [FSR 2](https://github.com/GPUOpen-Effects/FidelityFX-FSR2) |
| Relit probes | 0.95 ms, Xbox One. 0.47 ms, GTX 760 | [*The Division*](http://www.mrakobes.com/Nikolay.Stefanov.GDC.2016.pdf) |
| Ray-traced diffuse light | 7.1 ms, PlayStation 5. 2.65 ms, RTX 4070 | [*Assassin's Creed Shadows*](https://advances.realtimerendering.com/s2025/content/Advances%202025%20-%20Raytracing%20the%20world%20of%20Assassin's%20Creed%20Shadows.pdf) |
| Volumetric fog, 160×90×64 cells | 1.1 ms, console | [*Assassin's Creed 4*](https://www.advances.realtimerendering.com/s2014/wronski/bwronski_volumetric_fog_siggraph2014.pdf) |
| Ray-marched clouds | About 2 ms, PlayStation 4 | [Guerrilla](https://www.guerrilla-games.com/read/nubis-authoring-real-time-volumetric-cloudscapes-with-the-decima-engine) |
| Skin scattering, separable | 0.39 ms, PlayStation 4, 1080p portrait | [Activision](https://www.activision.com/cdn/research/Separable_Subsurface_Scattering_Expanded_Technical_Report_NEW.pdf) |
| Bloom | 1.0–1.4 ms, mid-range tablet | [One measurement](https://github.com/artembobkin/ImmersiveMapAndroid/issues/8) |

Dark skin has its own section in the [art direction](../art-direction.md#lighting-people). One more source matters to engineers: the [2026 study](https://arxiv.org/abs/2604.02055) cites work showing that subsurface scattering tuned on lighter skin makes darker skin too light. So scattering strength must be per character.

### Pipelines

Build every pipeline behind the loading screen, and cap them at 40 for the whole world (**ours**). A [Firefox bug](https://bugzilla.mozilla.org/show_bug.cgi?id=2083378) measured 120 pipelines at about 12–13 seconds cold on an RTX 3090, with no cache kept between visits. Chrome took about a third of a second once cached. **Source.** Without this, a player's first walk through the village could freeze.

## Budgets

### The two targets

| | Desktop | Phone | Where it comes from |
| --- | --- | --- | --- |
| Named device | MacBook Pro, M2 Max | Pixel 9a or iPhone 16e. Floor: Galaxy A56. | **Ours**; "mid-range" has to mean something |
| Frame | 60 fps, 16.7 ms | 30 fps, 33.3 ms | The plan |
| GPU time we may use | 14 ms | 22 ms | Phone: [Unity](https://unity.com/how-to/best-practices-for-profiling-game-performance) advises 65% of the frame to stay cool. Desktop: **Ours**, leaving room for the browser. |
| CPU time | 6 ms | 10 ms | **Ours** |
| Drawn at, then shown at | 1707×960, then 2560×1440 | About 1280×720; 960×540 on the floor device | [realism.md](realism.md#2-the-frame-to-build) and below |

**How far apart are they?** In 3DMark Wild Life Extreme Unlimited an [M2 Max MacBook Pro](https://benchmarks.ul.com/hardware/tablet/MacBook+Pro+16%E2%80%9D+(M2+Max,+2023)+review) scores 25,083. A [Pixel 9a scores 2,634 and an iPhone 16e 2,644](https://www.tomsguide.com/phones/google-pixel-phones/google-pixel-9a-performance-tested-heres-how-it-compares-to-the-best-cheap-phones), and a [Galaxy A56 1,383](https://benchmarks.ul.com/hardware/phone/Samsung+Galaxy+A56+review). That is 9.5 and 18 times less. After allowing for the longer frame, a phone can do about **7 times** (Pixel 9a) to **14 times** (A56) less work per frame. **Computed.**

720p has a quarter of 1440p's pixels, so on a Pixel 9a each pixel must still cost a bit over half as much, and on an A56 under a third. This is one native benchmark, not a browser. It is good enough to say that phones need their own settings, and no more.

Time for each pass, triangles, draws and what each model may use are in [realism.md](realism.md#6-new-budgets).

### Texel density

**Computed** for a 50° vertical field of view. At distance *d* metres, a screen *h* pixels high shows *h* ÷ (2 *d* tan 25°) pixels per metre.

| Distance | 1440p | 720p | Texels per metre |
| --- | --- | --- | --- |
| 1 m, talking | 1,544 px/m | 772 px/m | Faces: 2,048. Anything the player can put their face to: 1,024 |
| 3 m, walking past | 515 px/m | 257 px/m | World out of reach, and clothes: 512 |
| 10 m | 154 px/m | 77 px/m | Roofs, canopies, distant ground: 256 |

Phones drop the top mip, or two for the closest things. Detail maps repeat on top to carry the last step.

### Memory

| | Desktop | Phone | Where it comes from |
| --- | --- | --- | --- |
| Everything in the tab | 2.5 GB | 450 MB | No limit is published for iOS. WebKit engineers describe pages killed near the memory left, with [1.3 GB as an example](https://bugs.webkit.org/show_bug.cgi?id=269937), and [texture-heavy pages reload in a loop](https://bugs.webkit.org/show_bug.cgi?id=300782). Ours is a cautious guess. |
| Textures | 1.2 GB in a browser, 2 GB in the app | 160 MB | **Ours**. A pool that mips pass through. |
| Render targets and shadow maps | 330 MB | 60 MB | **Computed** |
| Meshes and animation | 500 MB | 40 MB | **Ours** |

One 2048×2048 map with mips takes 21.3 MiB uncompressed, 5.3 in BC7 or ASTC 4×4, 2.4 in ASTC 6×6 and 1.3 in ASTC 8×8 (**computed**). Khronos shows one sample model falling from 96 MB to 21 MB on the GPU ([artist guide](https://github.com/KhronosGroup/3D-Formats-Guidelines/blob/main/KTXArtistGuide.md)). **An uncompressed texture is a bug.**

### Download before play

| | Desktop | Mobile web |
| --- | --- | --- |
| Budget | **120 MB**, about 10 seconds at 100 Mbit/s (**computed**) | **20 MB** |
| Streamed after that, for the village | 500 MB | 120 MB |

[CrazyGames](https://docs.crazygames.com/requirements/technical/) allows 50 MB, and 20 MB for its mobile home page. [Poki](https://developers.poki.com/guide/web-game-engines) advises 5 MB, with 8 MB in total, and [says](https://sdk.poki.com/new-requirements) players leave after about 10 seconds. These numbers show what web players put up with. A photoreal village does not fit in 40 MB, so desktop asks for the full ten seconds and streams the rest. **They are not places we can publish:** CrazyGames requires [PEGI 12](https://docs.crazygames.com/requirements/gameplay/), and Poki rules out [open wounds and visible body fluids](https://sdk.poki.com/poki-quality-guidelines). An 18+ game needs its own site and an age check.

A starting split of the 20 MB, **Ours**: code 4, characters 4, models 3, textures 6, sound and voice 3. Show the elder's court first and load the rest while the player looks around.

- Compress meshes with meshopt: two to four times smaller than quantised vertices, and 1–1.2 bytes per triangle for indices ([meshoptimizer](https://github.com/zeux/meshoptimizer)).
- Send WebAssembly and textures with Brotli.

### HDR output, by platform

wgpu is version 30.0.2, **read** in its source unless marked. The plan is in [realism.md](realism.md#3-hdr-to-the-screen).

| Platform | Surface to ask for | What it tells us |
| --- | --- | --- |
| macOS, Metal | `Rgba16Float` with `ExtendedSrgbLinear`: linear values, 1.0 is white. wgpu turns on extended range itself. | Headroom now, the most possible, and for reference use |
| Windows, DX12 | The same pair, or `Rgb10a2Unorm` with `Bt2100Pq` | Brightness in cd/m², and where the system puts white |
| Vulkan | Whatever the driver lists | Headroom on Windows only |
| Chrome, Edge | `Rgba16Float` with `ExtendedSrgb`: **encoded** values. wgpu's `Auto` never gives HDR here. Since [Chrome 129](https://developer.chrome.com/blog/new-in-webgpu-129); Chrome 159 accepted it with no window (**run**). | Only that the screen is HDR, through `(dynamic-range: high)` |
| Safari | The same. Its [source](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/html/canvas/GPUCanvasContextCocoa.mm) has it, [MDN's data](https://github.com/mdn/browser-compat-data/blob/main/api/GPUCanvasContext.json) says it does not. **Not run.** | The same |
| Firefox | None. It refuses the format. | — |

- **Find out before the first frame:** configure a spare canvas and read back what the browser kept.
- **Ask again** when the window moves to another screen or the brightness changes, and ease to the new peak over half a second.
- **The interface:** in a window, our last pass decodes it and lays it at paper white. In a browser it is DOM, and the browser does that.
- `linear_to_srgb`, AgX and ACES in `post.wgsl` all clamp to white today, so HDR would be lost there even on the right surface.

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
| **Blood on ground** | One "stain map" that follows the player. The ground reads it for blood, soot, wet and trampled earth. A finer one near the feet holds footprints. | 1024×1024 over 64 m, and 2048×2048 over 20 m, about 1 cm per texel; 20 MB | 512×512 over 48 m, 1 MB | New; belongs with ground blending | Same |
| **Blood, arrows and holes on walls** | Small meshes clipped to the wall, sharing one texture | 128 marks | 32 marks | `Asset::project_decal_onto` does this on the CPU, and only a test calls it | Same |
| **Blood in the air** | Two or three ribbons per hit and 20–60 drops, each leaving a mark | 600 drops | 120 drops | None draws. [Step 11](realism.md#8-the-order-of-work). | Same, on the CPU |
| **Wounds** | The mask darkens and dents through the normal. Deep wounds use a prepared wound mesh behind a hole cut by an ellipsoid. | 2 deep wounds per person | 1 | New | Mask only |
| **Lost limbs** | Characters are built in parts with hidden caps at neck, elbow, shoulder, knee and hip. Hide the part, show the cap, drop a loose limb. Never slice at run time. | 4 loose limbs | 2 | `SetPartVisible` can hide a named part today | Same |
| **Ragdolls** | Animation first, then physics takes over, settles and freezes. For show only; the simulation decides who died. | 6 at once, 14 bones each | 2, 10 bones | `physics.rs` has **no joints**, and a body [falls through our ground](../physical-world.md#1-what-there-is-today) | Same, on the CPU |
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
| C2 | Drops, ribbons and landing marks | **High** | S–M | [Step 11](realism.md#8-the-order-of-work) |
| C3 | Character mask for blood, dirt and wet | **High**, for mud and rain as well | M | Second UV set on every character |
| C4 | Stain map on the ground | High | S | Step 3 |
| C5 | Half-resolution lit smoke and flashes | **Very high** in the gun years | M | A scene kept on screen |
| C6 | Instanced skinned crowds | High for battles | M–L | Character LODs |
| C7 | Prepared cuts, caps and wound meshes | Medium; rare moments | M | C3 |
| C8 | Ragdolls | Medium | M–L | C1 |
| C9 | Cannon debris and scars | High, but late in the story | S–M | C2, C4, C5 |

### Where combat stands against the village

**The village comes first, and the fight is built beside it.** The [plan](../plan.md#milestones) now says the same, as milestone 3. We looked for a reason to put combat first and found none:

- A fight uses everything the village needs: a surface, light, shadows, skinned animation, wind and ground. No combat item can be judged before those work.
- The village sets the calm that makes violence shocking.
- The prologue's hero is a child, and no gore is done to a child or by one.

**Start the fight in grey.** Two plain figures, one spear, one roll, hit-stop and camera, with no art and no blood. Whether fighting feels good is the largest untested risk, and finding out needs only a scene kept on screen and C1. Add blood when it is already fun without it.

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
| Distant figures, few bones | 160 | 36 |
| Who casts a sun shadow | Nearest 32 | Nearest 4 |

Counts are **ours**. What each may use is in [people.md](people.md#budgets). Skinned models do not draw as instances today (**read**), so each person costs at least one draw, plus one for every shadow map they appear in.

**A fight needs its own time.** Exploring already uses the whole desktop budget, so a fight pays for itself by drawing the scene smaller for as long as it lasts. On phones, keep 3 ms free while exploring. Lower the render scale before removing anything that tells the player what is about to hit them.

## Corrections to the plan

| Target | Before | Now | Why |
| --- | --- | --- | --- |
| Mobile download | 25 MB | 20 MB | The only published mobile bar we found |
| Phone | "Mid-range" | Pixel 9a or iPhone 16e, with a Galaxy A56 as the floor | These devices differ by a factor of two |
| Phone resolution | Not stated | About 1280×720 internal | Sized from the benchmark gap above |
| Phone GPU time | Not stated | 22 ms of 33 | Heat, from Unity |
| Pipelines and memory | Not stated | 40, and the table above | First-visit stalls and killed tabs |

The [realism plan](realism.md#6-new-budgets) then raised every desktop budget, and draws the scene below 1440p to pay for it.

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
- **Bevel and weighted normals**: a small rounded edge, and normals set so that large faces shade flat. Together they give worn edges that catch the light.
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
- **Alpha test, blend**: cut-out and see-through. Leaves are cut out, never blended, and temporal anti-aliasing smooths their edges.

**Materials**

- **PBR (physically based rendering)**: materials described by measurable properties, so that they look right in any light. It lets one asset work at four times of day.
- **Base colour (albedo)**: the colour with no light in it. Painted-in shadows would contradict our moving sun.
- **Roughness**: how blurred reflections are. It separates burnished earth, dusty earth, skin and cloth.
- **Metallic**: metal or not; almost always 0 or 1.
- **Normal map**: false surface tilt for detail too small to model. Ours is OpenGL style, green up, as glTF requires.
- **ORM map**: occlusion, roughness and metallic packed in red, green and blue. One texture instead of three.
- **Baking**: computing detail from a dense model, or its occlusion, into a texture or vertex colours.
- **Ambient occlusion (AO)**: how much a point is hidden from the sky. It sets things on the ground. We bake the fine part and compute the rest each frame.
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
- **G-buffer (deferred)**: colour, normals and depth drawn first and lit afterwards, so that marks, wetness and occlusion can change a surface before light reaches it.
- **Probe**: a point that remembers the light arriving from every direction. A grid of them carries bounced light.
- **Temporal anti-aliasing, upscaling**: building one steady, larger picture from several slightly shifted small ones. It needs **motion vectors**: how far each pixel moved since the last frame.
- **HDR, headroom**: keeping light brighter than white, and how much brighter than white a screen can go.
- **Shadow acne and peter-panning**: speckled shadows from too little bias, and shadows detached from feet from too much.

## What we do not know

- **Nothing here was measured on our engine.**
- **Phone costs are the weakest part.** We found no trustworthy published timing for shadows, leaves, hair, cloth or water on a current phone, and no costs measured in a browser.
- **WebGPU draw-call limits.** Chrome's guidance recommends render bundles and indirect draws ([Chrome](https://developer.chrome.com/docs/modern-web-guidance/guides/performance/large-scene-rendering)) but gives no ceiling.
- **iOS tab memory.** Apple publishes no figure.
- **Everyday houses on the Nigerian coast before the 19th century.** Evidence is good for Benin's court, fair for Yoruba courtyards and cloth, and poor for the Ijaw delta, where we found only general websites. It needs a person who knows the place, not more searching.
- **Measured colours for this coast.** We found no source for the colour of mangrove mud, creek water or beach sand. Those hex values are our guesses; calibrate them on dated, located photographs.
- **Whether our fighting feels good.** No document can answer that. The grey-box fight can.
- **How *Red Dead Redemption 2* and *The Witcher 3* handle blood, wounds and streaming budgets.** We found no technical account of the first and only extracts for the second.
- **Blood colours by hex.** Our values follow the direction of the bloodstain study, but no source gave us colours to copy.
- **Sources we could not open:** Sucker Punch's lighting slides (over our size limit), Ben Golus on alpha-to-coverage, Arm's blog on mobile effects. The *Soul*, *Insecure*, Hillaire and Arm documents were read directly.

No page we fetched asked us to identify anyone. Chrome's guidance describes itself as written for coding agents; we used it as information only.
