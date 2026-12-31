# Art scripts

Models are written as code, in Blender's Python. These scripts write to `out/`, and no model or texture is committed.

## Things carried and touched

[Build the five quest objects](blender/quest_things/build.py) in a fresh directory. Use Blender 5.1, KTX-Software 4.4 and gltfpack 1.3. The script checks the [pinned scans](../assets/landing-scans.json) from `landing-real/terms-10` and reads the actual wrists and jaw from the models listed in [grips.py](blender/quest_things/grips.py) and [boat.py](blender/quest_things/boat.py).

```sh
timeout 2400 blender -b --factory-startup -t 4 --python-exit-code 1 \
  -P art/blender/quest_things/build.py -- out/art out/art/quest-things/release \
  --bench path/to/rpg-look
```

The `desktop` and `web` folders each contain `quest_things.json`, the GLBs and shared KTX2 files. Keep each set together. The six plants share geometry and have separate timing channels in the Shy animation. Parcel and fish are two nodes of one model. The toe scrape changes the surface of the living root and leaves the climb height alone. The bitten leaf attaches to the goat's jaw at the leaf socket.

Before publishing, the build compares each grip rig with its current `people-skin` L0 model. It checks the joint hierarchy, local rest transforms and inverse bind matrices, then seals both folders and `people_skin.json` in `locked.sha256`.

The optional `--bench` needs ImageMagick, the local `targets/target_quest_things.png` drawing and the skin source models in `SKIN_SOURCES`. It renders the same fixtures in Cycles and the engine, including the hands at rest. The poses check contact and scale. The distance sheet pairs the 30 cm studies with centred crops at the 2.7 m orbit distance, rendered at 1440p. The game still has to solve the wrists during motion.

The stepping stones, seed pods, burnt stick, tide twig and leaf are [a pack of their own](blender/quest_things/SHORE.md).

## The Landing

[The current build](blender/landing_real/run.py) needs Blender 5.1 with NumPy and OpenImageIO, Python 3.11+, curl, ImageMagick 7 with DejaVu Sans and KTX-Software 4.4. Put `ktx` on PATH. Pass `--blender` if Blender is elsewhere. The optional `--gpu` selects Metal.

```sh
timeout 3600 python3 art/blender/landing_real/run.py out/art/landing-real --gpu
```

To build the smaller delivery alongside the self-contained models, use Python 3.14 for its zstd measurements. Put `gltfpack` 1.3 on PATH. The build calls it directly and works offline once the scans are present. To check the fit of a seated Dad, give the optional `--dad` argument his local GLB. Without it, both figures are grey. Neither character is baked into the place.

```sh
timeout 3600 python3 art/blender/landing_real/run.py out/art/landing-real --gpu --shared --dad out/art/dad-real/dad_seated_L0.glb
python3 art/gpu_textures.py --check
(cd out/art/landing-real && sha256sum --check --quiet locked.sha256)
```

The command verifies the [Landing scans](../assets/landing-scans.json) and [woodland sources](../assets/woodland.json), bakes the terrain and HDR sky, writes four GLBs and audits them before rendering the wide, waterline, net, leaf and neutral views. Point it at a folder beside `targets/` containing `target_01-landing.png` and `target_02-waterline.png` for the two comparison sheets. At the default 1664-pixel width it also pairs the native crops of the prints, bank, hull, creek bed, post, leaf line and canopy. Without those local references it still builds and labels the Cycles images. Use `--reuse-terrain` for a camera or prop change after the first bake. Rebuild the maps whenever the shore, the footprints, the paths or their sources change.

For the full comparison with both figures, give `--boy` a local GLB with the boy's `Walk` clip. The pose uses the passing step, 72% through the stride. The build removes the forward travel and places his planted foot on the path for the Cycles stills. The place models contain neither figure.

```sh
timeout 3600 python3 art/blender/landing_real/run.py out/art/landing-real --gpu --web --samples 16 \
  --dad out/art/dad-real/dad_seated_L0.glb --boy out/art/boy-real/woven01/boy_L0.glb
```

Add `--proof out/engine/bin/rpg-look` to the command above with the wide and waterline drawings and `target_01-landing-inland.png` and `target_01-landing-right.png` in `out/art/targets/`. This saves the linear frames and applies local exposure to the wide comparison. The plain reference images and the sky stay unchanged. Open `cycles_wide_after_sheet.png` and `cycles_waterline_sheet.png` for the first gate. Each of `wide`, `waterline` and `carver` gets an `engine_*_sheet.png` beside Cycles and an `engine_*_drawing.png` beside the drawing. The carver view is a matching crop of the wide frame.

To compare scans, run the builder with `--mud-study` in a separate folder beside `targets/`. It adds four Mud Forest files and stops after the three 900 × 700 crops beside the waterline reference. Use `--relief-study` for the two height treatments under the same light. The chosen bank uses the colour and roughness of Brown Mud with the small clumps of Brown Mud 03. The wet margin continues into rippled Brown Mud 02 below the tide. The relief follows the 1.3 m scan width near the two deep prints and eases back to 2 m away from them.

With `--shadow-pair`, inspect `cycles_shadow_sheet.png` for a jump in the shadows across the path. Both crops use the wide camera at the same resolution. The main posts, litter and placement of the trees and thatch stay fixed across levels.

With `--dad`, the build also writes `dad_with_paddle.glb` for the look bench. Its rigid paddle has a base-centre pivot. The original rig, poses and source file stay intact. Place this copy at `dad_carve` without an offset or turn. See [what moves at the Landing](../docs/places.md#what-moves-at-the-landing) for the individual nodes and their pivots.

Use `look.json` for the bench cameras, sky, exposure, sun and omissions. It names the current GLB. For the game it lists [each trunk beside the walk](../docs/places.md#trunks-at-the-landing) and [what every material is to the camera](../docs/places.md#what-the-camera-may-pass-through). `ground.json` locates the 80 tiles. Their embedded tangent normals use the second UV set. Keep the ten KTX2 files next to the model for the [ground shader](../docs/engine-steps.md#the-grounds-masks-and-layers). Scans are 4K for the ground and 2K for wood. The three dry reference layers are 2K per two metres. A single 2K mask covers 40 m. The shader applies wetness.

```sh
python3 art/blender/landing_real/audit.py out/art/landing-real/landing_lod*.glb
```

Open `engine_turn_comparison.png` for six pairs with Cycles above the engine, or `engine_turn_sheet.png` for the game alone. Both look around in 60° steps at 1.15 m above the stool pivot. The 120° and 180° views have drawings in `cycles_turn_120_sheet.png` and `cycles_turn_180_sheet.png`. The bench uses 2,810 m visibility. The web build keeps the colour and silhouette of the far crowns at 1K and takes their normal and surface maps from the 256 mip.

The level-zero JSON report includes a `frustums` entry for each direction. A draw here means one primitive placement whose transformed bounding box intersects the camera planes. It counts hidden objects, before any batching or occlusion. The extra bank and inland path have a separate triangle allowance across all directions. Their placements carry `extras.extension`.

For a walk around the place, build with `--shared` or `--web`, install NumPy in the host Python and give the bench a fresh output folder.

```sh
timeout 2000 python3 art/blender/landing_real/walk.py out/art/landing-real out/art/landing-views path/to/rpg-look
```

Add `--details` to make `engine_changes.png` with just the two log views, three views up the bank and the camera looking up at the roof in play. The bench renders these at 1280 × 720.

Read `engine_walk.png` across each row in 60° steps. The eight rows start at the log and end by the spring. The first frame uses the opening camera. The other 47 use the same vertical field of view and a 2.7 m shoulder orbit with 22 cm clearance above the exported ground triangles. Only the game shortens the orbit against solid props. Check for a camera caught behind the shelter separately in play.

`engine_turn_details.png` pairs the bank, work area, undergrowth and track with their reference drawings. `engine_film_sheet.png` checks the shelter from five frames of the second game film. The [camera samples](blender/landing_real/film-cameras.json) are in glTF metres, with a vertical field of view in degrees.

Home joins the Landing at village X 62, from Y 104 to 130. Use the 53 positions and normals in `home_join.json` for the west edge of the yard at every detail level. Both arrays use village axes, with Z up. The vertex positions are in metres. Keep the half-metre overlap in the planting. Hide the seven nodes tagged `extras.home_preview` when Home loads. They carry the temporary ground, vegetation and two distant houses. Rebuild the indirect light for the resulting set of static meshes.

To check that overlapping leaves add no haze through holes, run `blender -b --factory-startup -t 4 --python-exit-code 1 -P art/blender/place/check_haze.py -- out/art`. The 64 pixels inside the hole must match an unobstructed wall.

Each audit reads the exported geometry. The counts include repeated meshes and objects behind the camera. The 60 m split uses root positions for trees. The distant mud shelf belongs to the far count. Start at level 0 for M2 Max and level 1 for M4. Actual draw calls and frame times depend on the renderer.

The plain Cycles images keep every pixel for colour comparisons. The labelled copies identify the renderer on the sheets. The checksum list is written after both copies, the camera file and any shared assets.

Use `cycles_wide_honest.png` to judge bounced light. The art reference warms the underside of the shelter by multiplying clay colour on **indirect diffuse rays only** by (3.12, 2.58, 1.97), clamped to one. The honest frame bypasses that multiplication, with identical sun, sky, camera, view transform and exposure. The engine receives no bounce multiplier. The roof carries only local occlusion on UV1. Each bundle master sees the adjacent straw and the course above within 25 cm. Its weight is the opaque share of the straw, 0.605. The frame and the roof as a whole remain for runtime lighting.

The [ground material](../docs/engine-steps.md#the-grounds-masks-and-layers) uses the same wet response in `ground.json` and on every tile in `extras.ground`. Green already holds dry roughness in both the embedded 4K texture and the three shared layers. Mix roughness and colour by wetness, specular strength by wetness squared. Apply `normal_scale` (0.39) to the layer normals. Only isolated prints and puddles hold water in mask alpha. Rebuild older bakes once without `--reuse-terrain` to clear the creek.

Keep vertex tint independent of red wetness. At the second mooring, a small toe can fall between two mask samples. The bake samples each texel in the two prints on a five by five grid before draining the connected creek. The Cycles pools and mask use the same 7.5 mm drop from the unpressed surface.

Loose clods have no ground mask, so their vertex tint includes the damp colour of the broken soil. The dry scan's mean sRGB is recorded as `clay_tint` in the bake. Changing it invalidates `--reuse-terrain`. The [litter helpers](blender/place/litter.py) rest individual chips and curled leaves on each level's triangles.

The normal map strength comes from the Cycles material. Each export checks it against `normalTexture.scale` before and after packing. Both audits list it by material under `normal_scales`.

The plain glTF material carries the dry value in `KHR_materials_specular.specularFactor`. Thatch, green leaves, fallen leaves and wrack export the share left after their translucent lobe. The creek and pool shaders are Cycles references only.

The engine reads `water.draw` from each copy of `look.json`. [Creek settings](blender/landing_real/creek.json) describe the current, wind, optics, two stakes and the waterline of each floating dugout in glTF metres. Refit the outlines if the boats move. The overturned hull stays on land.

The loose thatch and the near mangrove sprays share [one opaque sheet](blender/place/blades.py). Its left half follows the dry fibres and the right follows the veins. The mesh carries the split tips and leaf silhouettes. The audit checks that packing preserves this binding and both sides of each blade.

The trees beside the walk are one skin each. [limbs.py](blender/place/limbs.py) grows a tree from a ring at its waist: rings share their vertices, and a fork gives each limb an arc of the ring and closes both sides over the crotch. A limb, a stilt root and a root that hangs from a limb all leave their parent on a collar, and the bark runs into them without a break. Wood thins at every shoot by what that shoot feeds. Twigs too thin to split a ring stand on the skin with a swollen foot.

The [bush mango](blender/landing_real/mango.py) is *Irvingia gabonensis* and the [mangroves](blender/landing_real/mangrove.py) are red mangrove, *Rhizophora racemosa*, each on a cage of stilt roots that leave the trunk between knee and head height. Four bush mangoes share one skin, and three of them one mesh of leaves. The fourth, by the log, has leaves of its own at level 0: he walks under it on ground higher than its foot, so each of its sprays is made by how near his eye passes along [his route](blender/landing_real/track.py). Within 2.6 m a spray folds along its stalk, within 2 m its tip curls over, and within 1.5 m each of its nine leaves is a card of its own that turns about its stalk. [The leaf sheet](blender/forest_bake.py) is drawn from the same numbers that place those leaves. Nine mangroves stand on the shoulder. Eight share three meshes of leaves, turned, scaled and leaned. The three behind the log stand on a wider cage, whose roots arch out to two metres from the trunk. The ninth, behind the shelter, is a mesh of its own, because the two boughs that frame the gable grow from its trunk. The leaning mangrove by the gable and the limbs over the mooring are skins as well. The mangroves that stand in the creek are still plain tubes: the walk never comes within six metres of one. The bark is Poly Haven's `bark_willow_02` for the bush mango and `japanese_zelkova_bark` for the mangroves, both CC0 and both in the [scan manifest](../assets/landing-scans.json). Photographs of the two species were for looking only.

The [oil palms](blender/place/oilpalm.py) by the path are *Elaeis guineensis*, two grown and three young. A palm makes no bark: each leaf clasps the stem, and its base stands there for years after the leaf is cut. The bases fall from the bottom up and leave rings of scar, so a grown palm is ringed below and clad under its crown, and a young one is clad to the clay. The stem, the mound of roots at its foot, the leaf bases and the feet of the lowest leaves are one skin. The leaves are a second mesh that sways about each leaf's own foot. Where his eye is among them, on the young palms, every leaflet is modelled: folded in a V along its own rib, set a few degrees up or down off the leaf's rib by turns, drooping towards the leaf's tip, of uneven length, and now and then torn short or straw-coloured at its end. Its two sides are two sheets back to back in the material `palm leaflets`, the upper dark and waxed, the underside pale and matt, and each shows from its own side only. Each half of the upper side faces a little outwards from its rib to its edge, so the sun draws a line down a leaflet and does not light it from end to end at once. The stalk below the leaflets is thick and carries spines. Overhead a cutout along each rib carries the mass and single leaflets stand out of it. Two palms often come out with the same leaves or the same bunch, and the grove stores such a mesh once ([plants.py](blender/place/plants.py)).

People cut the leaves that hang across a path. [sight.py](blender/place/sight.py) asks how much of his picture one leaf takes, at eye height from every step of [his route](blender/landing_real/track.py) and turned every way. A leaf that takes more than a quarter, or that comes within 1.5 m of his eye, is lopped at every level: a forearm of stalk is left, with a pale cut. The camera that follows him is not his eye. It stands 2.7 m behind him, and when he turns it away from a palm beside the walk it can back into that palm's crown.

A grown palm's bare stem is a stack of ledges, one for each leaf that stood there, and no two the same height round the stem. Years of rain have darkened it. Earth lies in the pockets above the ledges and their lips are worn pale. Lichen crusts it, paler than the scan itself: its tint is above one, and the export moves what is over one into the sheet ([tints.py](blender/place/tints.py)). Moss grows on the side that the afternoon sun never reaches, which the Landing gives each palm from [its sun](blender/landing_real/handover.py). At the clay an old stem stands on a mound of its own roots, half as wide again as the stem: the mound is old roots, matted and dark with the earth they hold, and new ones no thicker than a finger lie down its slope into the clay, crossing one another, with one in seven standing off it. The old leaf bases above differ in size, in angle and in how they were cut, and the oldest have weathered grey. Some have fallen, and ferns and rags of fibre lodge behind others. The stem's sheet is Poly Haven's `palm_bark`, CC0, toned greyer in [bark.py](blender/place/bark.py). The far trunks across the creek and the mooring stakes wear the mangroves' sheet, and the log keeps the old scan's occlusion and roughness.

The low growth along the verge is [tree profiles](blender/woodland/cards.py): one sheet each, a view of a bush or a sapling from one of eight sides. Behind the work area and the log they are the edge of the forest, and no forest ends on a line. `forest_front` in [layout.py](blender/landing_real/layout.py) says where it comes forward in thickets and where it stands back in bays. `forest_edge` in [horizon.py](blender/landing_real/horizon.py) puts brush of every height at the front, with gaps and with knee-high regrowth out on the swept clay, saplings behind it, the dark-leaved kinds of the understory at every depth behind those and tall crowns last. `forest_stems` stands trunks among them, most of them thin, some on stilt roots. Each carries the picture of a tree as tall as itself and is in the round for four fifths of its height, so that it ends among its own leaves and never in the air. Where the forest turns to the water behind the last land tree it is the same forest, with its own stems: regrowth in front, brush of every height and kind behind it, and tall crowns at the back, so that no line runs along its top. They are in the mesh of the bush mangoes' roots and wear that bark, because the model has no placement to spare. Fallen leaves drift against the forest's foot, in the mesh of the wrack. Its dark gaps are those dark leaves and the shadow of the afternoon sun, which stands behind it. Nothing is painted darker to make them. A sheet is edge-on to him at some step of the walk, so each one that comes within 2.6 m of his eye is stood up as two views a quarter turn apart about its own stem, each folded down the middle and twisted from foot to top.

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -t 4 --python-exit-code 1 -P art/blender/place/test_limbs.py
```

The [working timber](blender/place/timber.py) keeps the bark scan on the left of two 2K maps for colour and normals. Each cut face gets a 1,024-pixel square on the right, half a metre across. The seat, stump and loose log share this material. The Square uses the same growth rings and radial splits on the ends of the drum.

For a new place put `art/blender` and `art` on `sys.path`. Import meshes, scan materials, palm courses and ground layers from [place](blender/place). Use `place.surface.GROUND_RESPONSE` with the new mask and bounds. The Landing keeps its own light in `landing_real/frame.py`. Call `sky.bake(out)` only in a disposable scene because it resets Blender.

### Shared delivery

**Use `shared/look.json` for engine level 0.** The self-contained level 0 with its lossless 4K surface map exceeds the engine's 128 MiB per-file limit. The export warns and keeps it for Blender checks. Self-contained levels 1–3 still fit.

The four meshopt GLBs reuse one set of BC textures beside them. The six tiles close to a foot or hand get 1024² normals and the other 74 get 256². The three wood sets stay at 2048² because the stool, poles and canoe all come close to the player. Leaves, nets and thatch use opaque geometry.

`shared/sizes.json` counts each level with its textures, sky, ground and camera descriptions. Select the level in the loader when measuring a level other than the default. Each resource is compressed independently with zstd and decoded to check it. The GPU estimate counts BC mip blocks, 48-byte vertices and 32-bit indices. It excludes render targets, lighting resources, instance data, allocator overhead and characters.

The texture converter uses NumPy and OpenImageIO from Blender when the current Python lacks them. Colour mips average linear light and carry an sRGB label. Height stays independent of RGB. Cutouts weight colour by alpha and fit coverage to the material cutoff as closely as the texel count allows. Normal vectors are renormalised at each level. Surface and mask channels stay linear.

### Web delivery and comparison

The complete build below takes a release [look bench](../crates/rpg_look/README.md) for the final three comparisons. Leave off `--bench` to build both packages without rendering the engine sheet.

```sh
timeout 3600 python3 art/blender/landing_real/run.py out/art/landing-real --gpu --web \
  --dad out/art/dad-real/dad_seated_L0.glb --bench crates/rpg_look/target/release/rpg-look
(cd out/art/landing-real && sha256sum --check --quiet locked.sha256)
```

Point the loader at `shared/` for desktop or `web/` for web. Both have the same filenames and four identical models. The desktop camera file starts at level 0 and web at level 1. Web starts the wood, clay and silt at 1024², and the clay's and silt's surface maps at 512². The bush mango's and the mangroves' bark keep 1024² colour and normals, because the eye comes close to them. The occlusion, roughness and metalness maps of every wood start at 256²: the two barks, the log, the hewn poles and the adzed hulls. Their relief is in their normals. The oil palms' sheet starts its colour and normals at 512², three to five metres from the walk, and the rest at 256². The spear colour uses 512². Web uses 512² for litter. The clay inland wears the ground's own colour sheet, with no sheet of its own. Distant crowns keep 1024² colour and use 256² normals and surface properties. The 80 tile normals keep their original resolution. Each smaller mip is copied byte for byte, with the same BC5 or BC7 format and transfer function. These packages require BC texture support.

Keep the single mask at 2048² on both. The first metre of prints is the reason. In a 52 × 52 texel patch centred at glTF (0.42, −3.38) in XZ, the decoded BC7 alpha peaks at 70/255 (13.7 mm). The 1K mip sampled back at the same centres peaks at 40/255 (7.8 mm). Only 17 samples still contain at least 5 mm of water, down from 40.

Each `landing_lodN.tints.json` lists linear gain, material peaks and the number of texels that would exceed one. The exporter divides each material’s vertex RGB by one scalar. It moves that gain into the albedo, limiting each bright texel by its largest channel to preserve hue. Materials and levels sharing a map recover their own gain through the base colour factor. The spear, ground away from the tiles and fallen leaves have separate variants so their highlights do not change the cane, tiled ground or roof.

The six frames in `engine_web_sheet.png` compare the shipped web and desktop BC mip chains on the same level 1 mesh at 1920 × 1080. Use a bench with BC5 normal reconstruction and BC7 colour support.

To compare again after a renderer change, use Blender's image libraries and the same release bench.

```sh
timeout 900 blender -b --factory-startup -t 4 --python-exit-code 1 -P art/blender/landing_real/web.py \
  -- out/art/landing-real --bench crates/rpg_look/target/release/rpg-look
```

## The Square

Use the same tools as for the Landing web build, including Python 3.14. Put `target_03-square.png` in `out/art/targets/`. The build verifies the 16 [shared CC0 scans](../assets/landing-scans.json) and the [CC0 tree and leaf files](../assets/woodland.json). It skips the Landing’s bank studies. Keep each place in its own output folder.

```sh
out=out/art/square-forest
timeout 5400 python3 art/blender/square_real/run.py "$out" --gpu
python3 art/blender/square_real/audit.py "$out"/shared/square_lod*.glb
python3 art/blender/square_real/daylight.py out/art/targets/target_03-square.png "$out/cycles_wide_plain.png" "$out/cycles_wide_nobounce_plain.png"
(cd crates/rpg_look && CARGO_BUILD_JOBS=4 timeout 900 mbx build --release --locked)
timeout 1200 python3 art/blender/square_real/compare.py "$out" --bench crates/rpg_look/target/release/rpg-look
(cd "$out" && sha256sum --check --quiet locked.sha256)
```

Use `shared/look.json` on desktop and `web/look.json` on the web. Both load the same four meshes and 60 tiles. The web set starts at level 1. See [the pivots](../docs/places.md#what-moves-in-the-square) and [the plant kit](../docs/plants.md#square-kit). The tree maps keep their full resolution in both sets. Read `KHR_materials_diffuse_transmission` on leaves. It uses the same texture as the front face.

The [builder](blender/square_real/build.py) also accepts one stage at a time. Run `sky` and `bake` before rendering. Use `grey` to overlay the layout, `bare` to meter the clay in open sun, `tree` for the ground and crown, and `render` for the whole set. The sky meter integrates the upper half of the actual EXR. There is no change to clay colour for indirect rays. Compare `cycles_wide_sheet.png` and inspect `cycles_post.png`, `cycles_root.png`, `cycles_earth.png` and `cycles_opening.png`.

Run `render --views approach crossing step` to walk from the tree to the game at the boy’s eye height, 1.15 m above the ground. Add `--level 1` to check the web mesh. The builder puts those pictures in `lod1/`. The full build pairs both levels in `cycles_approach_levels.png`, `cycles_crossing_levels.png` and `cycles_step_levels.png`.

The final check compares the pivots of all 86 movable nodes across four levels. It also compares the forest and great tree leaf positions, triangles, cutouts and wind data at levels 0 and 1. Run `run.py "$out" --finish` to repeat those checks, rebuild the web set and write new checksums.

Run `render --no-bounce` to keep a second wide frame with zero bounces. The engine comparison draws the packed desktop and web models through [the look bench](../crates/rpg_look/README.md). Read `engine_wide_sheet.png`, `engine_post_sheet.png` and `engine_root_sheet.png` at full size. Only the wide camera has target art. The other two sheets keep it for context.

Set the exposure from open clay at noon. Its median luma was 212 at EV 11.7. The `meter` stage turns the sky white and the surfaces black. From 1.6 m above the yard it records a fisheye and a full panorama. Read `sky_share.json` and `sky_share_lod1.json` for the cosine-weighted share of sky overhead and the share within 20 degrees of the horizon. Both use the same holes as the leaves in the model. The engine draws the noon sky with the same colours, sun and exposure. Both start the haze at the eye with 1,190 m visibility. The wide Cycles sheet uses a volume. Its extinction is 3.912 / 1190 per metre. Its scattering albedo is 0.95 and its anisotropy is 0.7. The air extends from four metres below ground to 36 m above it. Short views keep the comparison formula with a fixed near-air weight of 0.02. The new tree line admits about 14% of the sky near the horizon. The volume traces light through those gaps.

To compare the two, run the builder with `render --level 1 --width 832 --samples 12 --air volume` and again with `--air law`. Both keep the same geometry and bounces. Use a fresh output folder for a new comparison. Run `daylight.py` on the target and the two plain images. Its `haze_luma_5_50_95` covers the left tree line, the shade under the eaves and the far houses.

The daylight check reads a rectangle of earth between the figures and the roots. It reports the 5th, 25th, 50th, 75th and 95th percentiles of luma for the ground, forest, roof, trunk, drum under the roof, gap between roots and open clay. It also reports the share of bright pixels, the median length of bright runs in target pixels and two bark swatches. It fits a brightness threshold per image and also reports the share above a fixed 155 out of 255. These are image measurements. Leaf shadows, litter and pale dust can all affect them.

## Things the boy carries

Start with an empty folder. Use Blender, KTX-Software and ImageMagick.

```sh
timeout 360 blender -b --factory-startup --disable-autoexec -t 4 --python-exit-code 1 \
  -P art/blender/props/build.py -- out/art/props out/art/landing-real/target_01-landing.png --gpu
(cd out/art/props && sha256sum -c locked.sha256)
```

Use `beach_stone.glb` and `bush_mango.glb` up close. Add `_lod1` before the extension at a distance. Keep the KTX2 files beside them. The palm sits at the origin, in metres with +Y up.

Draw `beach_stone` or **one** of `bush_mango_green`, `bush_mango_ripe` and `bush_mango_bruised`. The three skins share the same shape and position. UV1 holds each object's own visibility. The shadow on the card belongs to the Cycles pictures only.

The meshes and textures are original work for the game. The crop on the left of each picture comes from the Landing drawing. It shows scale. The cord stays off the loose fruit.

## Local exposure study

Set `RPG_SAVE_EXR=1` on the normal Landing or Square build to keep the linear camera frames alongside the PNGs. The EXR and PNG use the same Cycles samples. To compare a frame before and after local exposure, pass its EXR and the matching camera settings to Blender.

```sh
out=out/art/landing-real
timeout 120 blender -b --factory-startup -t 4 --python-exit-code 1 \
  -P art/blender/place/local_exposure.py -- "$out/cycles_draft.exr" "$out/look.json" "$out/exposure"
```

Use `cycles_edge.exr` for the waterline. At noon use the Square's `cycles_wide_plain.exr` and its own `look.json`. The comparison leaves the source image, the sky and the export alone.

## Earlier studies

These scripts predate the photoreal target. Keep the useful parts of their plans.

| Scripts | Keep | Replace |
| --- | --- | --- |
| `village.py` and `home.py` | Layouts, room and door sizes, the kit's half-metre grid, how parts join | Shapes that are rounder, thicker or more bent than a real house. Every surface. |
| `surfaces.py`, `painted_wall.py`, `pot.py`, `dress.py` | What is painted on the wall, the strip layout, the wet versions, the baking code | Colour, height and roughness made from noise. Start from scanned materials. |
| `shed.py`, `board.py`, `landing.py`, `craft.py` | Everything in [What a rebuild must keep](../docs/places.md#what-a-rebuild-must-keep), the named nodes, the family marks and the ground's `wet` channels | Shapes, every surface, and what the old budgets forced, listed on the same page |
| `forest*.py` | Species, sizes, spacing, wind channels, the shy leaf's movement | Leaves, bark and triangle counts |
| `goat*.py`, `quadruped.py` | Rig, gaits, clips and checks | Body shape, face and coat |
| `scene.py`, `places.py` | **The sky, which the owner likes**, the cameras, the haze and the map | The yard, the forest balls, the grey figures and the flat water. They render in EEVEE, so their pictures pass no gate until they can use Cycles. |
| `house.py` | Nothing but the example of a pipeline | The design |
| `kit.py`, `shapes.py`, `gpu_textures.py` | All of it | — |

How to judge a picture is in the [art direction](../docs/art-direction.md#draw-the-target-then-match-it).

| Script | Makes |
| --- | --- |
| `village_home.py` | Everything for the family home, from nothing to one contact sheet, in about two minutes |
| `blender/surfaces.py` | The village's two shared 2048 sheets, `earth` and `palm`, and the tint and roughness that make each one wet |
| `blender/painted_wall.py` | The family's painted wall in its two states |
| `blender/village.py` | The kit of house parts, and `House`, which joins them |
| `blender/home.py` | The family home, a second house and the kit laid out, at four levels of detail |
| `blender/scene.py` | Pictures of them with a sun, a sky, a yard and two people for scale |
| `village_places.py` | Everything for the Meeting Shed and the Landing, to one contact sheet each. The pictures need the home and the forest built first |
| `blender/craft.py` | The third shared 2048 sheet, `craft`: hull wood, carved posts, nets, the fish trap, creek mud |
| `blender/shed.py` | The Meeting Shed, at four levels of detail |
| `blender/board.py` | The board game: a 1024 texture set, named pits and 48 loose seeds |
| `blender/landing.py` | The Landing: ground, shelter, five canoes, trap, racks and nets, at four levels |
| `blender/places.py` | Pictures of both, standing in the whole village |
| `blender/house.py` | A round earthen house with bundled thatch, two levels of detail, one 2048 texture set |
| `blender/pot.py` | A coiled clay pot with a painted band, one 1024 texture set |
| `blender/cannon.py` | The plain shape of a ship's gun, as input for `dress.py` |
| `blender/dress.py` | Worn iron and oiled wood, baked on to a plain hard-edged model |
| `blender/look.py` | A picture of a GLB, framed like LeptosKit's `render_model` example |
| `blender/kit.py`, `blender/shapes.py` | Shared code: noise, patches, baking, export |
| `gpu_textures.py` | BC7 or ASTC textures that LeptosKit accepts |

```bash
python3 art/village_places.py out/art --draft        # after the home and the forest
python3 art/village_home.py out/art/home --draft    # needs ImageMagick for the sheet; see the skill for the engine's pictures
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 \
    --python art/blender/house.py -- out/house
```

Tested with Blender 5.1.1. The commands from here to a picture in the engine are in the [modelling-pipeline skill](../.agents/skills/modelling-pipeline/SKILL.md).

`house.py` makes a round house, which is the wrong shape for this coast, where rectangular, mud-plastered, palm-thatched houses are common.
