---
name: game-3d-modelling
description: Model, texture, rig and export assets for this game within its budgets, including making characters and weapons ready for combat. Use when making, buying, adapting or reviewing a character, weapon, machine, building, prop, plant or terrain piece, when unwrapping or baking, painting weights, making blend shapes, wounds or LODs, preparing glTF, or checking whether an asset may ship.
---

# Game 3D modelling

The goal is photoreal. Shapes, colours and proportions come from [docs/art-direction.md](../../../docs/art-direction.md), and the picture to match from [docs/look-targets.md](../../../docs/look-targets.md). Terms are defined in the [vocabulary](../../../docs/research/graphics.md#vocabulary). Budgets below come from the [realism plan](../../../docs/research/realism.md#6-new-budgets), and those for people from [people.md](../../../docs/research/people.md#budgets); if they differ, those pages are right.

## Before you model

1. **Find the target picture**, and its camera and light.
2. **Collect real references** for this place and object, with sources and with measurements. At least five photographs. "African village" is not a reference. The home village is on the Nigerian coast. Each people is invented and may blend several real cultures, but they must not blur into one look. Keep patterns, carving, hair and dress in separate parts, and mark them provisional until the peoples are named. Read [how they are told apart](../../../docs/art-direction.md#telling-the-peoples-apart).
3. **Say what it is for.** Say too what happens when it is touched, carried, hit or rained on. Seen from 2 m or 50 m? Moving? One copy or two hundred?
4. **Look for a scan** of each material it is made of, under an [allowed licence](../asset-sourcing/SKILL.md).
5. **Block it out in grey at true scale** beside a 1.7 m adult and the boy. Look at it from the game camera. Go on only when the silhouette is right.

## Shape

- **Village: bands.** Earth walls in courses, joined cloth strips, layered palm thatch, rounded edges. No horizontal grooves on ordinary houses; in Benin they mark rank. No two neighbouring bands match, and the joins show.
- **Lisbon: grids.** Squared stone, tile and window bays, chipped at the corners.
- **Use measured sizes.** Do not enlarge, thicken, tilt or round anything for character.
- **Finish every scale**: outline, large forms, small forms, surface. Things are used, mended and dirty, and the wear is where hands, feet and rain would put it.
- Model what changes the outline or can be seen from the side at 2 m. Bake the rest from a high-detail source into normal and height maps.

## Budgets

**Build a high-detail source first, with no triangle limit, and pass gate one with it.** The numbers below are only for what is exported. They are ceilings from the [realism plan](../../../docs/research/realism.md#6-new-budgets), and the engine has not proved them yet. Until it has LODs and culling on the GPU (step 9 there), keep each view within [these limits](../../../docs/engine-steps.md#triangles-for-each-view). Ground follows [the mask table](../../../docs/engine-steps.md#the-grounds-masks-and-layers): never darken a texture or a vertex colour for wetness.

| Asset | Desktop LOD0, triangles | Phone LOD0 | Materials | Texture set |
| --- | --- | --- | --- | --- |
| Hero, speaking cast, with hair and clothes | 80,000 | 25,000 | 4: skin, eyes, hair, cloth | Head 2K, body 2K, hair 2K, tiling pores |
| Villager, near | 25,000 | 8,000 | 3 | 2K, shared by several |
| House | 120,000 | 10,000 | 4, shared | Tiling scans, trim sheet, detail maps |
| Tree | 40,000 | 5,000 | 2, shared | 2K leaves, tiling bark |
| Prop, held or examined | 15,000 | 2,500 | 1, shared | 2K |
| Prop, background | 1,500 | 500 | 1, shared | Atlas |

- **LODs:** each has about half the triangles of the one before, down to about 2,000 for a house and 300 for a prop. People have five levels of their own, in people.md. Trees end as an impostor. The phone's LOD0 is one of the desktop's lower LODs.
- **Texel density:** 2,048 texels per metre for faces, 1,024 for anything the player can reach, 512 for the rest of the world and clothes, 256 for roofs and canopies. Detail maps repeat on top. Phones drop the top mip.
- **Triangles** stay above 10 pixels in area at the distance where that LOD is used. Avoid long, thin ones.
- **Few materials.** Every extra one costs a draw call for each object, in the frame and again in each shadow map.
- Reuse meshes. Turned, scaled and tinted copies draw together only if mesh and material are shared.

## Mesh

- Quads while modelling. Clean, watertight, no inner faces, normals facing out.
- Edge loops around eyes, mouth, shoulders, elbows, hips and knees. Three loops at every bending joint.
- Bevel edges that catch light, and weight the normals.
- One unit is one metre, Y up. Origin at the base, on the ground. Scale and rotation applied.
- Split a building so that roof, walls and doors can be reused.

## Textures

- **Three maps:** base colour (sRGB), normal (linear, OpenGL, green up), and ORM (linear: occlusion red, roughness green, metallic blue).
- **No light in base colour.** No shadows, highlights or gradients that pretend to be the sun. It moves.
- **Start from a scan** for earth, bark, wood, stone and leaves. Work by hand goes on top, and must be impossible to tell from the scan beside it.
- Keep the average base colour near the palette, and inside 30–240 per channel unless the palette says otherwise. Vary it within a surface.
- **Break the repeat**: blend two materials by height, add variation at metre scale, and place dirt and damp by hand.
- **Roughness does the storytelling:** burnished by hands, dusty by the path, damp at the base. Ground and walls also need to look right wet: darker and smoother.
- Use tiling scans and trim sheets for buildings and ground. Our bands suit a trim sheet exactly. Make a unique texture only for faces, important cloth and story items.
- **Bake occlusion** to a second UV set or vertex colour. The engine can use a second UV set for occlusion today. On characters that set is required, with no overlaps, because blood and dirt will use it too.
- Splash and stain the lowest 10–20 cm with the ground's colour, so that things sit in the world.
- Leaves: cut-outs, not blended, with coverage preserved in mips and few overlapping layers. Point their normals outward from the canopy for soft shading.
- Ship as KTX2: BC7 for desktop, ASTC for phones. The engine refuses Basis Universal and supercompressed KTX2 today, and reads three-channel normals, so do not use BC5 yet.

## People

- Sculpt from several real people from named places. The result must not be any real person's likeness, private or public. Real proportions, life-size hands and feet, uneven faces.
- Set the average skin colour from the palette, not from a photograph. Take pores, creases and marks from scans. Palms, soles, lips and knuckles differ.
- Eyes need a wet line at the lid, a cornea with its own highlight, and an iris behind it.
- Teeth are separate meshes, slightly uneven and right for the age, set in gums, with a wet highlight. Model the tongue and the dark inside of the mouth. Render every speaking head smiling, talking and neutral.
- Spend time on the roughness map. It is what makes dark skin read.
- Hair is strands, drawn as cards with real partings, edges and regrowth. Read [Code My Crown](https://www.unilever.com/files/code-my-crown-dove-unilever-guide.pdf) before you begin.
- **Rig:** everyone uses the [one shared skeleton](../../../docs/research/motion.md#the-skeleton), with the same names, axes and A-pose, so that they can share animation. Clips hold only its bones. Twist, corrective and face joints are helpers, and lower levels of detail drop them. The [budgets](../../../docs/research/people.md#budgets) say how many.
- **Weights:** at most four bones per vertex, adding up to 1. Test in deep squat, arms overhead, twisted torso and clenched fist. The boy will do all of them.
- **Blend shapes** on the head mesh only. Start with blink, brows, smile, frown, jaw and about twelve mouth shapes for speech.
- Cloth moves with a few extra bones and the shared wind. No simulation.

## Ready for combat

Do this from the first character, even before fighting exists. It is cheap now and expensive later.

- **Clean second UV set**, no overlaps, about even density, seams away from the face and chest.
- **Loops where a cut would go:** neck, shoulder, elbow, hip and knee. Adults who fight get hidden caps there. Children never do, and they have no wounds.
- **Wounds come from medical references:** recess, flesh, edge. Bone is rare. On dark skin the edge is lighter than the skin.
- **No blood, dirt or damage in the base textures.** The engine adds them, and they must be able to wash off.
- **No deep red cloth on anyone who fights.** It hides blood.
- **Weapons:** the tip and edge read at 5 m in plain black. Pivot at the grip. Add named points for the grip, second hand, tip and muzzle.
- **Machines:** show the working parts. The player should see what will move, and why it hurts.
- **Things that break** are modelled in pieces beforehand. Nothing is cut while the game runs.

## Export and check

- glTF binary (`.glb`), meshopt-compressed, with names that mean something: `village_house_a_lod0`.
- **Nothing binary goes into Git.** Add the asset to the manifest with URL, SHA-256, licence and author.
- **Openly licensed, or made for this game.** CC0 and CC BY for anything; MIT, Apache-2.0 and BSD also for models, rigs and data. Read the licence on the asset's own page and record the credit line. For MIT, Apache-2.0 and BSD, save the notices in `assets/notices/<catalogue id>.txt`. Nothing that forbids delivery to a browser, and nothing ripped or copied from a game.
- For bought or generated work, check topology, scale, texel density and colour as strictly as for your own. Rework it until it belongs on this coast.

## Before you say it is done

- [ ] Gate one: a `cycles_` picture stands beside its target, and the differences are listed.
- [ ] Gate two: an `engine_` picture stands beside the Cycles one, and the differences are listed.
- [ ] You opened both, in the village's golden hour and at noon.
- [ ] It holds at 1 m and it reads in solid black at playing distance.
- [ ] Triangles, materials, texture sizes and bones are listed, and within budget.
- [ ] LODs change without a visible jump.
- [ ] Bending joints were tested in the four poses.
- [ ] A speaking head was judged smiling as well as neutral, close up.
- [ ] Characters have the second UV set and the cut loops.
- [ ] Period and place were checked against [the "never" list](../../../docs/art-direction.md#never-on-this-coast): no savanna, zinc or plastic in the home village, and no wave-pattern pavement in Lisbon. Anything [out of period](../../../docs/art-direction.md#out-of-period-by-default) is there on purpose, and you said why.
- [ ] Source, licence, author and hash are in the manifest, and any notice is in `assets/notices/`.
- [ ] You said what is still wrong with it.
