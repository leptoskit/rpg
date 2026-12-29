# Openly licensed assets

What we can use, what we must make, and how the options compare. Checked on 29 December 2026. Every recommended asset is in [assets/catalog.toml](../../assets/catalog.toml) with its author, licence, link and credit line. To add one, follow the [asset-sourcing skill](../../.agents/skills/asset-sourcing/SKILL.md). CC0 and CC BY are allowed for anything, and MIT, Apache-2.0 and BSD for models, rigs and data. This survey looked only for CC0 and CC BY, so a new search may find more.

## Recommendation

**Start from scans, and make by hand what belongs only to this place.** The [art direction](../art-direction.md#where-surfaces-come-from) is photoreal, so scanned materials and models are the first choice for ground, bark, wood, mud, stone and leaves. No open set of a Nigerian coastal village exists at any quality, so the people, houses, cloth and tools are ours to make.

| Part of the slice | Base | Why |
| --- | --- | --- |
| Ground, mud, sand, plaster | Poly Haven: red laterite soil, brown mud with leaves, damp beach sand, clay plaster | Scanned, CC0, and the right materials for this coast |
| Bark, leaves, wood, rope, wicker | Poly Haven palm bark, ambientCG rope, net and wicker | Scanned, CC0. **Leaves, forest bark, thatch and weathered timber still have to be found.** |
| Trees and plants | Photographs of the real species, with scanned bark and leaf sheets | No scanned oil palm, raffia, mangrove or silk-cotton tree light enough to use was found |
| Houses | Built in Blender on the kit's layout, from scanned earth and plaster | Nothing open has the right shape |
| Faces and bodies | ICT-FaceKit heads joined to Meta MHR bodies, with our own skin, eyes, hair and cloth | Real scanned shape, 57 face shapes and separate teeth. MIT and Apache-2.0, so [their notices ship with the game](../../.agents/skills/asset-sourcing/SKILL.md#7-credit-it). See [realistic people](people.md). |
| Movement | Quaternius Universal Animation Library 1 and 2, plus Mesh2Motion | CC0, one skeleton, and they cover walking, talking, sitting, carrying, farming and later combat. Good for blocking a scene. Check weight and timing on a real body before shipping one. |
| Light | Poly Haven pure skies | Real skies to check our own sky and light against |
| Sound | Kenney audio, single Freesound clips | CC0, small, easy to replace |

**This survey searched for a hand-painted look first, so its scanned entries are few.** A second search, for scans only, is the next piece of work here. Stylised sets such as the Quaternius MegaKits, 3DTextures.me and the hand-painted animals are marked `placeholder` in the catalogue: block a scene out with them, and never ship them.

### Decisions for the owner

1. **Paid Quaternius versions.** The free zips hold part of each pack. The Source version of the second animation library ($14.99) should add a bow set, and the Source version of the base characters ($19.99 or more) adds ordinary and teenage bodies. Both pages still say CC0.
2. **A Sketchfab account.** 82 of the entries need one to download. The 19 Freesound clips need an account there.
3. **Coconut and cassava: settled.** Both are allowed where they make the game better, because the owner prefers an interesting game to strict accuracy. Europeans brought coconut to this side of Africa, and cassava is American, so [say why](../art-direction.md#out-of-period-by-default) when you use one. Oil palm, raffia palm, yam and plantain need no reason.

## What we must make

Nothing usable was found under an open licence for these.

**People**

- The boy at eight, his parents, the elder and his friends. The free base characters are two superhero bodies with no child, no jaw bone and no face shapes.
- Speaking faces that hold up in a close-up. The [base models](people.md) supply shape, face shapes and teeth. The skin, eyes and hair are ours, and children's faces are sculpted by hand.
- Hair as one set: low crops, cornrows, threaded and plaited styles, puffs, locs, grey elder hair. There are good starting pieces, but they do not match each other.
- Nigerian dress: tied wrappers, draped cloth, headties, beads, woven raffia and cotton patterns.
- Portuguese sailors, merchants, clergy and townspeople of the 1600s.

**The village**

- Rectangular mud-and-wattle houses with palm-thatch roofs, compound walls, kitchens and stores.
- Carved doors, house posts and household stools.
- Dugout canoes and paddles, basket fish traps, cast nets and net floats.
- Oil palm and raffia palm. Iroko and other tall forest trees with buttress roots.
- The healer's house, herbs and tools, and anything used in worship. Design these with someone who knows the tradition.
- Yam mounds and farm plots. Palm-oil making. Calabashes, cooking pots, water jars, raffia mats and bags.
- Water: creek, tide line, foam and wet sand.

**Ship and Lisbon**

- A walkable caravel, with a hold and cabins.
- Lisbon landmarks, period azulejos, patterned stone paving, market stalls and dock machinery.

**Animation**

- A child's walk, run and play. Adult clips on a small body look wrong.
- Local work and manners: pounding with a tall mortar, carrying on the head, paddling, casting a net, climbing a palm, greeting an elder.
- Most of the black-powder and cannon work, listed under [Combat animation](#combat-animation).

**Combat**

- Nigerian bows, quivers, spears, shields and blades.
- Wound textures and layered wounds on a character. None were found.
- Smoke that hangs and drifts, and flames.
- Forest animals: duiker, bushbuck, red river hog, forest buffalo, leopard, monkeys.
- Low clay furnaces and the paired bellows of a West African smith.

## Comparison by category

### Characters

| Option | Licence | Verdict |
| --- | --- | --- |
| Quaternius Universal Base Characters | CC0 | Placeholder only: not realistic. Free zip: one man (14,318 triangles), one woman (15,060), dark and light skin. 65 joints. |
| Quaternius Modular Outfits - Fantasy | CC0 | Later, for sailors and townspeople after changes. European. |
| ICT-FaceKit Light | MIT | **Base for heads.** Scanned adults. Keep its notice. |
| Meta MHR | Apache-2.0 | **Base for bodies.** Scanned adults, with twist bones. Keep its notice. |
| MakeHuman and MPFB | CC0 output | **Body proportions only**, for children and elders. We rendered its "African" head, and it is a caricature. Its 2K skins have light baked in. |
| Canino3d boy, man and girl | CC BY | Not recommended. Modern clothes, 57,000 to 105,000 triangles, and the boy looks close to a well-known film hero. |
| Blender Studio human base meshes | CC0, read on [Blender's page](https://www.blender.org/download/demo-files/) | Sculpting reference. Clean shapes with no skin or rig. |
| KayKit and Kenney characters | CC0 | Too toy-like for close conversation. |
| Quaternius Fantasy Races | Quaternius licence | **Rejected.** It bans passing the files on. |
| Microsoft Rocketbox | MIT | Allowed, but good for distant crowds at most. Keep its notice. Includes four children. |

Hair: cornrows and short locs from Sketchfab, and beaded cornrows and afro puffs by Elvaerwyn from MakeHuman. The MakeHuman pack says "CC-BY" with no version, on the page and in the files, so ask before shipping it. The Open Source Afro Hair Library blocked automated reading, so its licence is unchecked. A person should look: it is the most relevant collection there is.

### Everyday animation

| Set | Licence | Skeleton | What it gives |
| --- | --- | --- | --- |
| Quaternius Library 1, free | CC0 | 65 joints, Unreal-style names | 43 clips: idle, talk, walk, jog, sprint, sit, push, swim, dance |
| Quaternius Library 2, free | CC0 | The same | 43 clips: harvest, plant, water, carry, fold arms, lean on a rail, nod, chop |
| Mesh2Motion | CC0 | 66 joints, nearly the same names | More than 200 clips: greet, listen, drum, pray, sit on the ground, fish, pull a rope, climb |
| 100STYLE | CC BY 4.0 | Its own | 100 walking styles, including old age. 16.2 GB in full, so take single clips. |
| KayKit | CC0 | Its own | 161 snappy, toy-like clips. Second choice. |

Rejected: LAFAN1, Bandai Namco and ZeroEGGS (non-commercial), and Mixamo (its terms could not be read, and it is known not to allow passing files on). The CMU site did not answer.

### Combat animation

**The best news in this survey: most of the fighting we need already exists, under CC0, on the skeleton we recommend for walking and talking.** An attack can blend into a run without a retarget between unlike rigs. The two Quaternius libraries share one skeleton. Mesh2Motion uses almost the same one, with one extra joint and small name changes, so it needs a single mapping.

Twenty Mesh2Motion combat clips were sampled and drawn as stick figures to check that they do what their names say. "Quaternius" below means the free zips.

| Need | What exists | State |
| --- | --- | --- |
| Bow: draw, aim, release | Mesh2Motion: pull, hold, release | Usable standing still. No walking, crouching or turning while drawn. |
| Bow: nock, aim up and down | Credited to Quaternius Library 2, but not in its free zip | Probably in the paid version |
| Spear thrust and throw | Mesh2Motion: one of each, plus polearm idle and run | A start. Needs low and high thrusts, a walk, and recovery. |
| Spear block | Mesh2Motion weapon block | A two-handed overhead block. Adapt it for a spear shaft. |
| Sword and shield | Both: light and heavy combos, block, dash, shield raise and bash | Good |
| Fists and kicks | Both: jab, cross, hook, kicks. ACCAD motion capture for weight. | Good |
| Dodge and roll | Mesh2Motion: dodge back, left and right, and roll, with and without root motion | Good. No forward dodge. |
| Hits | Both: chest, head, knockback | Thin. Needs direction, legs, and heavy or light versions. |
| Deaths | Mesh2Motion: four, plus one that spins | Good start. Needs death by direction and dying slowly. |
| Getting up | Both: one, from the back | Needs one from the front |
| Long gun: hold, walk, run, fire | Mesh2Motion rifle clips | Usable for a musket with a changed grip |
| Pistol: aim and fire | Both | Usable |
| **Matchlock or flintlock loading** | Only modern magazine changes | **Must be made**: pour, ram, prime, set the match, present |
| **Cannon crew** | Nothing | **Must be made**: sponge, load, ram, run out, prime, fire, step clear. Push, rope-pull and kneel clips help. |
| Paired moves, disarms, finishers | Nothing | Must be made. This is the largest part of the *Witcher* feel. |
| Drawing and stowing each weapon | One generic draw | Must be made |
| Skinning a kill, riding | A seated idle only | Must be made |

Three cautions:

- Aiming while walking needs animation layers and masks, which the [engine lacks](../engine-gaps.md). With them, the standing bow clips go much further.
- The Mesh2Motion knockback clip ends on a bad last frame.
- These clips are for adult bodies. They are for the grown hero, not the boy.

The catalogue marks combat "later", which includes the fight arena in the [plan](../plan.md). Block out that arena with these clips, the placeholder spear and the plain bow.

### Nigerian coast: plants and shore

| Need | Best found | Verdict |
| --- | --- | --- |
| Mangrove | Tall Mangrove Tree by Matt Bodner, CC BY, 3,096 triangles | Placeholder. Slightly stylised. The separate root clusters by lucq22 have photographic textures. |
| Coconut | Palm pack by W_illness, CC BY | Placeholder. Stylised. |
| Oil palm | One 1.1-million-triangle model by Hervé Rey, CC BY | Reference. Model our own from photographs and this one. |
| Raffia palm | Nothing | Make |
| Plantain | Banana Plant by evolveduk, CC BY | **Use** with changed fruit |
| Iroko | Nothing as a model. Photographs only. | Make |
| Rainforest | Tropical Forest pack by Aki, CC BY: kapok, banyan, ferns | Placeholder. Stylised, and some parts look untextured in the preview. |
| Creek and beach | Poly Haven mud and damp sand | **Use** for the ground. The water itself is engine work. |

Baobabs, acacias and other savanna plants are "maybe" or left out.

### Nigerian coast: village

There is no rectangular Nigerian house, carved door, Nigerian canoe, fish trap or raffia work in 3D under an open licence. What helps:

- **Building:** the thatched clay house, and a repeating thatch piece its author calls raffia palm.
- **Water:** a clean reconstruction of a 10 m North American dugout, for the hollowed-log form.
- **Tools and pots:** Korean museum scans of a tall wooden mortar and pestle. They are light, plain, and close to the West African shape. Five clay pots by FunWithBlender.
- **Music:** a scan of an hourglass talking drum. The djembe and kora are not from this coast and moved to "maybe".

**Museum pieces are reference only.** The Museum of West African Art in Benin City shares scans under CC BY, which makes it the best source for real Nigerian form. Its pot pages give no age or purpose, and some pots are ritual objects, so ask before copying one. Its shrine heads, figures and ritual pot are left out of the catalogue. The Benin plaque of a Portuguese soldier is listed as evidence for costume and as Benin court art, most of which was looted in 1897. It must never be a prop.

The round huts found are the wrong shape for this coast. Models sold as "tribal" were rejected.

### Animals

The goat, rooster, hen, chick, hare and crocodile found are all hand-painted, so they are placeholders. No realistic one was found that is light enough to use.

**The animal the boy must run from** can be blocked out with either of two hand-painted models by Duc Tran: the crocodile, with 3 clips, or a tiger with 8 clips. The final animal has to be made.

For hunting, there is a toon buffalo and an elephant to block out with. No usable duiker, bushbuck, red river hog or monkey was found. A large set of African animals on Sketchfab was rejected because the same account uploads a film character.

### Weapons

The Dutch matchlock (1,727 triangles, 17th century) is the best find. The rapier and halberd are light and usable. A museum model of a Portuguese nobleman's rapier gives the right hilt. The flintlock pistol is later than the early 1600s in shape.

Nothing Nigerian was found. The models named "West African style" are invented fantasy pieces. Start the bow from the plain wooden one in the OpenGameArt archery set, and draw the rest from museum references.

### Blood, smoke and fire

- **Blood:** the splatter masks by johndh are sharp and can be tinted. The 32 painted splats by knittel are placeholders. Both are CC BY 3.0.
- **Smoke:** Kenney's smoke sprites, CC0, as placeholders. Bake our own from a Blender simulation.
- **Muzzle flash:** one hand-drawn stand-in. A set of 16 was rejected because it credits a stock-art company.
- **Fire:** one animated cartoon flame, as a placeholder. Bake our own.
- **Wounds:** nothing.

### Ship

| Option | Licence | Verdict |
| --- | --- | --- |
| Caravel by Ginny Sutton | CC BY 4.0 | **Best base.** A 15th-century Portuguese caravel, 75,666 triangles, 55 MB before compression. |
| Stylized Pirate Ship by Maksim Batyrev | CC BY 4.0 | Reference for a walkable layout |
| Poly Haven pinnace and Dutch ships | CC0 | **Best surfaces.** Realistic, rigged, 17th century. Dutch, so for harbour ships and as reference for rigging. |
| Nao Victoria by Javier López Cuadrado | CC BY 4.0 | Rigging reference |

Poly Haven covers barrels, baskets and a cannon. Ships taken from *Assassin's Creed* are on Sketchfab under CC BY. They are ripped, whatever the page says.

### Lisbon

The Medieval Village MegaKit can block out plaster walls, tiled roofs, arches and stairs. Three matching Portuguese village houses by AlexFerrart3D help with proportions.

For azulejos, photographs of real panels from about 1590 to 1651 (CC BY 2.0) are the right source for making our own. A CC0 set of 72 tiles exists but is at most 256 pixels wide, and was made with AI help.

### Machines

A stylised treadwheel crane, a capstan, a turning water wheel, bellows, a forge and an anvil are all light enough to block out with. The windmill needs Portuguese sails. A museum model of an Archimedes' screw and a real 17th-century pulley block show how things worked. No period pump, olive press or printing press was found.

### Surfaces and skies

**Poly Haven and ambientCG come first.** Both are CC0 and scanned or photographed, with height, normal and roughness maps. 3DTextures.me and its sister site, stylizedtextures.com, are sculpted and exaggerated: for blocking out only.

### Sound

Kenney's packs cover interface, footsteps and impacts. Single CC0 recordings cover beach, night, goat, rooster, church bells, creaking timber, musket, flintlock, cannon, arrows, swords, punches and falls. We still need a Nigerian soundscape: talking drum, village voices, rainforest and creek. Sonniss and BBC sounds are not openly licensed.

### Sources ruled out

| Source | Reason |
| --- | --- |
| Fab and Quixel | The Fab Standard License forbids passing files on, even free ones. Only Fab items marked CC BY could qualify. Those were not surveyed. |
| Smithsonian 3D | CC0, but nothing useful for this setting. Its own site refused automated reading. |
| Khronos sample assets | Mixed licences. Good for testing the engine only. |
| Ripped, or from accounts that upload ripped work | Not theirs to license |

## How this was checked

- **On the asset's own page: 93.** The licence was read at the listed link.
- **In the host's own record for that asset: 71.** 66 are Sketchfab models and 5 are Wikimedia photographs. Sketchfab began blocking page reads part-way, so its public record for each model was used.
- **On the site's licence or index page: 12.** Nine 3DTextures.me surfaces and three MakeHuman face packs, whose own pages do not state a licence.

Not done:

- Almost nothing was downloaded. Style was judged from previews. Topology, UVs, skin weights and textures are unseen until someone opens the files.
- Free archives were listed for the seven main Quaternius packs. Kenney and KayKit archives were not.
- Sounds were not listened to.
- Cultural and historical notes come from general knowledge and page text. A Nigerian historian or artist should review the village list.
- Nothing has been tried in LeptosKit.
