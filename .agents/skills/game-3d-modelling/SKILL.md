---
name: game-3d-modelling
description: Model, texture, rig and export assets for this game within its budgets, including making characters and weapons ready for combat. Use when making, buying, adapting or reviewing a character, weapon, machine, building, prop, plant or terrain piece, when unwrapping or baking, painting weights, making blend shapes, wounds or LODs, preparing glTF, or checking whether an asset may ship.
---

# Game 3D modelling

Shapes, colours and proportions come from [docs/art-direction.md](../../../docs/art-direction.md). Terms are defined in the [vocabulary](../../../docs/research/graphics.md#vocabulary). Budgets below are copied from the [research](../../../docs/research/graphics.md#budgets); if they differ, the research is right.

## Before you model

1. **Collect real references** for this place and object, with sources. At least five. "African village" is not a reference. The home village is on the Nigerian coast. Each people is invented and may blend several real cultures, but they must not blur into one look. Keep patterns, carving, hair and dress in separate parts, and mark them provisional until the peoples are named. Read [how they are told apart](../../../docs/art-direction.md#telling-the-peoples-apart).
2. **Say what it is for.** Seen from 2 m or 50 m? Moving? One copy or two hundred?
3. **Block it out in grey at true scale** beside a 1.7 m adult and the boy. Look at it from the game camera. Go on only when the silhouette is right.

## Shape

- **Village: bands.** Earth walls in courses, joined cloth strips, layered palm thatch, rounded edges. No horizontal grooves on ordinary houses; in Benin they mark rank. No two neighbouring bands match, and the joins show.
- **Lisbon: grids.** Squared stone, tile and window bays, chipped at the corners.
- Exaggerate the big form. Leave detail for where the eye should rest.
- Model what changes the outline. Put the rest in a normal map, or leave it out.

## Budgets

| Asset | LOD0 triangles | LODs | Materials | Texture set |
| --- | --- | --- | --- | --- |
| Hero, speaking cast | 18,000 | 9,000 / 4,500 / 2,000 | 2 | Body 2K, head 1K |
| Villager | 9,000 | 4,500 / 2,000 / 900 | 1 | 2K, shared by several |
| House | 8,000 | 4,000 / 1,500 / 400 | 2, shared | Tiling plus trim sheet |
| Tree | 5,000 | 2,500 / 1,000 / impostor | 2, shared | 1K leaves, tiling bark |
| Prop, examined | 2,500 | 1,000 / 300 | 1, shared | Atlas |
| Prop, background | 500 | 200 | 1, shared | Atlas |

- **Texel density:** 512 texels per metre for the world and clothes, 1,536 for faces, 256 for roofs and canopies. Phones drop the top mip.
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
- Keep base colour near the palette, and inside 30–240 per channel unless the palette says otherwise.
- **Roughness does the storytelling:** burnished by hands, dusty by the path, damp at the base. Ground and walls also need to look right wet: darker and smoother.
- Start with tiling textures and trim sheets. Our bands suit a trim sheet exactly. Paint a unique texture only for faces, important cloth and story items.
- **Bake occlusion** to a second UV set or vertex colour. The engine can use a second UV set for occlusion today. On characters that set is required, with no overlaps, because blood and dirt will use it too.
- Darken and tint the lowest 10–20 cm toward the ground's colour, so that things sit in the world.
- Leaves: cut-outs, not blended, with coverage preserved in mips and few overlapping layers. Point their normals outward from the canopy for soft shading.
- Ship as KTX2: BC7 for desktop, ASTC for phones. The engine refuses Basis Universal and supercompressed KTX2 today, and reads three-channel normals, so do not use BC5 yet.

## People

- Sculpt from several real people from named places, and no single private person's likeness. No caricature: stylise planes, posture, hair, hands and cloth.
- Paint skin from the palette. Do not sample it from photographs. Palms, soles, lips and knuckles differ.
- Spend time on the roughness map. It is what makes dark skin read.
- Hair: big sculpted masses first, partings and edges as design, cards only at the edge. Read [Code My Crown](https://www.unilever.com/files/code-my-crown-dove-unilever-guide.pdf) before you begin.
- **Rig:** at most 75 bones for main characters and 55 for villagers. Same bone names and A-pose for everyone, so that they can share animation.
- **Weights:** at most four bones per vertex, adding up to 1. Test in deep squat, arms overhead, twisted torso and clenched fist. The boy will do all of them.
- **Blend shapes** on the head mesh only. Start with blink, brows, smile, frown, jaw and about twelve mouth shapes for speech.
- Cloth moves with a few extra bones and the shared wind. No simulation.

## Ready for combat

Do this from the first character, even before fighting exists. It is cheap now and expensive later.

- **Clean second UV set**, no overlaps, about even density, seams away from the face and chest.
- **Loops where a cut would go:** neck, shoulder, elbow, hip and knee. Adults who fight get hidden caps there. Children never do, and they have no wounds.
- **Wounds are three clean shapes:** recess, flesh, edge. Bone is rare. On dark skin the edge is lighter than the skin.
- **No blood, dirt or damage in the base textures.** The engine adds them, and they must be able to wash off.
- **No deep red cloth on anyone who fights.** It hides blood.
- **Weapons:** the tip and edge read at 5 m in plain black. Pivot at the grip. Add named points for the grip, second hand, tip and muzzle.
- **Machines:** show the working parts. The player should see what will move, and why it hurts.
- **Things that break** are modelled in pieces beforehand. Nothing is cut while the game runs.

## Export and check

- glTF binary (`.glb`), meshopt-compressed, with names that mean something: `village_house_a_lod0`.
- **Nothing binary goes into Git.** Add the asset to the manifest with URL, SHA-256, licence and author.
- **CC0 or CC BY only, or made for this game.** Read the licence on the asset's own page and record the credit line. Nothing ripped from a game, and nothing copied from *Fable*.
- For bought or generated work, check topology, scale, texel density and colour as strictly as for your own. Restyle it until it belongs.

## Before you say it is done

- [ ] It reads in solid black, from the game camera, at playing distance.
- [ ] It was rendered in the village's golden hour and at noon, and you opened both images.
- [ ] Triangles, materials, texture sizes and bones are listed, and within budget.
- [ ] LODs change without a visible jump.
- [ ] Bending joints were tested in the four poses.
- [ ] Characters have the second UV set and the cut loops.
- [ ] Period and place were checked against [the "never" list](../../../docs/art-direction.md#never-on-this-coast): no savanna, zinc or plastic in the home village, and no wave-pattern pavement in Lisbon. Anything [out of period](../../../docs/art-direction.md#out-of-period-by-default) is there on purpose, and you said why.
- [ ] Source, licence, author and hash are in the manifest.
- [ ] You said what is still wrong with it.
