# A photoreal frame

How our engine gets from the pictures it draws today to the [targets](../look-targets.md): what is missing, the frame to build, what it costs, and in what order. The engine's faults are listed in [engine-gaps.md](../engine-gaps.md). Written on 29 December 2026.

**No pass was timed for this page.** Times are our estimates for an M2 Max, scaled from [published costs](graphics.md#technique-costs). **Run** means we ran it, **read** means found in source code, and **computed** means arithmetic.

## 1. What separates our frame from a modern one

Our engine pictures beside the targets and the Blender ones, worst first:

1. **Nothing is lit by its own sky.** The background is flat grey. Shade comes from a built-in grey studio with a lamp at a fixed angle (**read**).
2. **Light never bounces and is never blocked.** Under the thatch is one flat tone.
3. **Shadows are missing, or solid rectangles** under leaves.
4. **Surfaces are one colour and one roughness.** Wet mud is black, because it has nothing to mirror.
5. **There is no air.** The far bank is as sharp as the near post.
6. **Edges crawl.** Nets and thatch fringes are broken lines, and pots show their polygons.
7. **Skin, hair and leaves are plastic.** No light passes through them.
8. **There is no camera.** Nothing is ever too bright or out of focus.

## 2. The frame to build

Draw at **1707×960** and rebuild **2560×1440** from several frames. *GTA VI* is [reported](https://www.kitguru.net/gaming/matthew-wilson/gta-6-includes-advanced-ray-tracing-even-on-base-consoles/) to draw at about 1440p with ray-traced light, at 30 fps. We have half its time per frame, and [no ray-tracing hardware before M3](https://developer.apple.com/videos/play/tech-talks/111375/) or in browsers. Pixels are what we give up.

| Pass | We build | Instead of | ms |
| --- | --- | --- | --- |
| Sun shadows | Four 2048 cascades, leaf-shaped, softer with distance | Virtual shadow maps | 1.8 |
| Surfaces and light | A compact G-buffer, then light. Hair, glass and water stay forward. | 4× MSAA forward | 3.6 |
| Blocked light | XeGTAO, and a short march to the sun for contact | Baked occlusion alone | 0.5 |
| Bounced light | Baked probes, relit every frame | Distance fields, lightmaps | 0.4 |
| Sky and clouds | The owner's painted sky, in one small map | Ray-marched clouds | 0.5 |
| Reflections | A half-size march through depth, then probe, then sky | Mirrored views (water has one) | 0.7 |
| Haze and light shafts | A 160×90×64 grid, lit by shadows and probes | Streaks drawn from the sun | 0.6 |
| Skin, hair, leaves, cloth | Separable scattering, hair cards, leaves that pass light | Hair strands | 0.5 |
| Wetness and marks | Written into the surface before light | Painted over the picture | 0.2 |
| Water | Its own thread | | 2.5 |
| Smoke, spray, rain | Lit cards at half size | Simulated volumes | 0.4 |
| Steady edges, full size | [FSR 2](https://github.com/GPUOpen-Effects/FidelityFX-FSR2)'s method (MIT), in WGSL | MetalFX, DLSS | 1.1 |
| Exposure, bloom, output | Linear light, one tone curve at the end | A curve in each material | 0.6 |
| Motion blur | Depth of field is extra, in conversations only | | 0.4 |
| **Total** | | | **13.8** |

**Why this bounced light.** *The Division* stores what each probe sees as small patches of surface, and relights the patches as the sun moves: 600–800 probes a frame in [0.95 ms on an Xbox One](http://www.mrakobes.com/Nikolay.Stefanov.GDC.2016.pdf). A 300 m village at 4 m spacing needs about 11,000 probes, or 2 MB (**computed**). Sun, moon and fires all bounce, browsers can run it and Blender can bake it. Its limit: a broken wall keeps its old bounce.

**Phones** draw at 1280×720 with 4× MSAA in one forward pass, two shadow cascades, baked occlusion, the same probes and sky, simple haze, and no screen reflections. They still [draw through HDR](../engine-gaps.md#the-shared-frame).

## 3. HDR to the screen

**One place owns the output.** The renderer hands over a linear picture and knows nothing about the window. One last pass maps tones to the screen's peak, lays the interface over at paper white, and encodes for that surface. Today several files each assume an 8-bit window, and turning on `prefer_hdr` alone would send encoded values to a linear surface (**read**).

- **In a window it is ready now.** wgpu 30.0.2 offers HDR surfaces on Metal, DX12 and Vulkan, and on Metal and DX12 says how much brighter than white the screen can go (**read**).
- **In a browser,** Chrome 159 accepts an HDR canvas (**run**, with no window). Safari is unclear and **not run**. Firefox refuses. No browser says how bright the screen is, so start at twice white and give the player a slider. [Each platform in detail](graphics.md#hdr-output-by-platform).
- **One picture, both screens:** the [*Gran Turismo 7* curve](https://blog.selfshadow.com/publications/s2025-shading-course/pdi/supplemental/gt7_tone_mapping.cpp) (MIT) takes the peak as a number. Grade before it.

**Proof, without trusting a screenshot. None of it has been run.**

1. Draw patches at 0.5, 1, 2, 4 and 8 through the real pass into a texture, and read the numbers. On a linear surface 0.5 must read 0.5, not 0.735.
2. With no headroom, the HDR picture must equal the standard one.
3. Ask macOS for the headroom in use before the window opens, and while it shows the patches.
4. Look at the built-in display, which offers up to 16×; the external one offers none (**run**). Our white must match an ordinary app's beside it. A camera with locked exposure gives the 4× patch's ratio to it.

## 4. The sky the owner likes

It is four colours and one noise pattern, in `sky()` in [scene.py](../../art/blender/scene.py). So it can be the same sky, not a likeness.

1. **Port it exactly** to a shader. Draw the sky alone in both and compare the pixels.
2. **Give it real brightness.** For the 6,000 lux of golden-hour sky in [our table](../art-direction.md#village), 1.0 in Blender must equal about 5,450 cd/m². To look as bright as his pictures, expose at **EV 12.1, not 13** (**computed**).
3. **Move it with the sun.** Keep his colours at the hours we have. Between them, follow [Hillaire's sky model](https://sebh.github.io/publications/egsr2020.pdf), which also gives the sun's colour. Add the glow round the sun: the Landing target has it and his sky does not.
4. **Light everything from it.** Redraw one small cube map as the sun moves. Shade, reflections, haze and water all read that map.

**One warning.** Blender lights the scene with a second, brighter sky: at noon its sun gives 1.35 times the sky's light, where our table says 5 (**computed**). With one honest sky, shade gets darker, and bounced light must fill it.

## 5. Detail at scale

- **Culling:** a compute pass drops hidden objects, then hidden clusters, and writes one draw for each mesh and material. [Browsers cannot batch them](https://web3dsurvey.com/webgpu).
- **LODs** come from [meshoptimizer](https://github.com/zeux/meshoptimizer), made offline. Far trees become flat pictures. *Nanite*-style geometry needs 64-bit atomics, which browsers lack.
- **No virtual shadow maps.** *Fortnite* [halved their resolution](https://www.unrealengine.com/tech-blog/virtual-shadow-maps-in-fortnite-battle-royale-chapter-4) for the sun to reach 60 fps.
- **Textures** ship as BC7 and BC5 for computers, ASTC for phones. Sharper mips stream into a fixed pool.
- **Unused modules:** finish `megabuffer.rs` and the culling in `meshlet.rs`; replace `gi_sky.rs` and `screen_space.rs`. [Why](../engine-gaps.md#written-but-nothing-calls-it).

## 6. New budgets

| | Desktop, app and web | Phone |
| --- | --- | --- |
| GPU time | 14 ms, at 60 fps | 22 ms, at 30 fps |
| Triangles: camera, and all shadows | 3 million, 3 million | 150,000, 50,000 |
| Draws recorded | 1,500 | 300 |
| Textures in memory | 2 GB app, 1.2 GB web | 160 MB |
| Memory for the tab | 2.5 GB | 450 MB |
| Download before play, then streamed | 120 MB, 500 MB | 20 MB, 120 MB |
| [People](people.md#budgets): talking, near, far | 80,000, 25,000, 600 | 25,000, 8,000, 600 |
| House, tree | 120,000, 40,000 | 10,000, 5,000 |
| Held prop, background prop | 15,000, 1,500 | 2,500, 500 |
| Texels per metre: faces, within reach, beyond | 2,048, 1,024, 512 | Half |

## 7. What the living world needs

| When this happens | The frame needs |
| --- | --- |
| Footprints, ruts, puddles | A height and wetness map around the player, 1 cm a texel over 20 m |
| Grass and leaves bend | A map of who pushed where, and motion for bent leaves |
| Wet, dusty or bloody clothes; wounds | A small mask for each character, read before light |
| Blood, scorch and cuts on things | Decals that change colour, normal and roughness before light |
| Ripples, splashes, dust | Pushes sent to the water; particles lit by probes and shadows |
| Breaking, picking up, moving | Objects that move without rebuilding batches and keep their last place |

## 8. The order of work

Each step is one engine pull request. [Engine steps](../engine-steps.md) names the scene, camera, target and one visible difference for each, and has full briefs for 1, 2 and 3. Limits are in milliseconds, for an M2 Max at 2560×1440 and a 10-core M4 at 1920×1080. The M4 stands for an ordinary buyer's computer and runs [lighter settings](../engine-steps.md#two-machines).

| # | Build | Picture | Test | M2 Max | M4 |
| --- | --- | --- | --- | --- | --- |
| 0 | Split `shader.wgsl` into modules | None changes | Old pictures identical | 0 | 0 |
| 1 | Sky, sun, exposure, haze | Landing | Sky matches Blender's | 0.5 | 0.4 |
| 2 | Sun shadows | Landing | A tree behind the camera casts | 1.8 | 2.2 |
| 3 | Surfaces, wet and blended ground | Waterline | PNG and KTX2 agree | 0.3 | 0.3 |
| 4 | [Shared frame](../engine-gaps.md#the-shared-frame), occlusion | Landing | Open ground is unblocked | 3.8 | 3.7 |
| 5 | One output, HDR and standard | Patches | The four proofs above | 0.6 | 0.7 |
| 6 | Steady edges, upscaling | Landing, walking | Settles to a 64-sample picture | 1.1 | 1.4 |
| 7 | Relit probes, local reflections | Under the shelter | A box matches Cycles | 0.4 | 0.5 |
| 8 | Reflections, lit haze | Landing, Spring | A mirror matches a second camera | 1.3 | 1.1 |
| 9 | Culling, LODs, streaming | Whole village | GPU and CPU hide the same things | Saves | Saves |
| 10 | Skin, eyes, hair, cloth, leaves | Boy, laughing | Nothing returns more light than it got | 0.5 | 0.4 |
| 11 | Marks | Waterline | Same events, same marks | 0.2 | 0.2 |
| 12 | Lens | Parents | A still camera blurs nothing | 0.4 | 0.4 |

With water and smoke, both come to 13.8.

**At the same time:** once 0 is in, 1, 2, 3 and 5, which then meet only in a few lines of `renderer.rs`. Then 4. Then 6, 7, 9 and 11. Then 8, 10 and 12. Step 5 must land before 6, which needs a linear picture. Bounced light waits for 7 because it is drawn with what 4 provides. We are least sure of 2 and 4, so time them first, by [this method](graphics.md#how-to-time-a-pass).

**The Landing test.** What takes our Landing to the first target, in order: **1** replaces grey with a low sun, a warm sky and a pale far bank. **2** draws long shadows with a thatch edge. **3** turns one flat orange into dry earth, wet mud and puddles. **Water** joins at the seam in **4**, which also sets posts and pots on the ground. At that point it is the same place at the same hour. **7** warms the underside of the thatch, **8** lays the sun's path on the mud, **6** steadies the net, **10** lights leaves from behind, and **11** adds the footprints. The rest is art: finer nets, litter, uneven ground and two people.

## What we will not reach

A still frame can come close. *GTA VI* has fixed hardware, twice our time and a far larger team. We fall short in number, variety and faces that act.

| Target | Within reach | Not | A player notices |
| --- | --- | --- | --- |
| Landing, waterline | Light, mud, water | True reflections of things off screen | Puddles change as you look down |
| Square, spring | Houses, sun, shafts | Every straw and leaf | Thatch at arm's length |
| Boy, parents | Skin, eyes, cloth | Single hairs, captured acting | When they talk |
| Fire at night | Warm, moving light | A shadow from every flame | Light through a wall |
| Lisbon, rain | Wet stone, 190 people | Thousands | Repeated faces |
| Fight, rain | Wet cloth, blood | True cloth on everyone | Cloth through a limb |
