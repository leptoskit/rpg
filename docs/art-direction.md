# Art direction

How the game should look, written so a modeller, a lighting artist or an agent can act on it and check the result. The game is **photoreal**: a frame should look filmed. The renderer that has to get us there is planned in [research/realism.md](research/realism.md), and what it lacks is in [engine-gaps.md](engine-gaps.md).

Unless a line cites a source, it is our decision. Numbers marked **starting value** have not been tested in a render. Calibrate them on the first frame the owner approves, then edit this file. This is the look for the whole game; the village comes first.

## The look in five sentences

1. The world looks filmed: real materials with real wear, lit by one real sun and sky, seen through a camera held by someone who is there.
2. The village, on the Nigerian coast, is **red earth underfoot, gold thatch overhead**, and blue-and-cream cloth on dark skin, between black-green rainforest and a grey creek, in wet, warm air.
3. Lisbon turns that upside down: **pale stone underfoot, red roofs overhead**, straight, stacked and steep, with raking light and long blue shadows.
4. Shade is lit by the sky and by light bouncing off the ground, dark skin is shaped by its highlights, one wind moves everything, and every frame has one thing to look at.
5. When violence comes the light stays beautiful: blood is the only deep red in the frame, it follows the blow, and it leaves marks.

## The bar

**The bar for fidelity is *Grand Theft Auto VI*.** We mean how real its light, skin, hair, plants, water and crowds look. It is never something to copy: no place, person, prop, costume, interface or mission of ours comes from it, or from any other game.

What sets us apart is where we are. We know of no game that has shown this coast, or this Lisbon, at this fidelity. Being exact about the place is worth more than being spectacular.

A frame is photoreal when all of these hold. Our engine pictures so far fail every row:

| | A photograph has | Ours fails when |
| --- | --- | --- |
| **Light** | One sun, one sky, and light that bounces | Shade is flat, or the same everywhere |
| **Surface** | Variation at every scale: across the wall, across a hand, across a grain of sand | One colour and one roughness cover a whole wall |
| **Contact** | Things dirty, dent, stain and shade what they touch | A pot could be lifted off the picture |
| **Air** | Haze, dust, damp and smoke that catch the light | The far trees are as sharp as the near post |
| **Edges** | No edge is perfectly sharp, perfectly straight or repeated | You can see the polygon, or find the same crack twice |
| **Camera** | A lens, an exposure, a shutter | Everything is in focus and nothing is ever too bright |

## Draw the target, then match it

Work starts from a picture of the finished result, not from a list of parts. The target pictures are described in [look-targets.md](look-targets.md).

1. **Pick the target** for this place and this light. If there is none, ask for one before you model anything.
2. **Match its camera**: position, lens, time of day, exposure.
3. **Gate one, the asset.** Render it in Blender **Cycles** beside the target. This proves the shape, the surface and the light on it. Nothing goes to the engine until it holds here.
4. **Gate two, the renderer.** Render the same view in **our engine** beside the Cycles picture. Every difference now belongs to the renderer or to the export, not to the artist.
5. **List the differences**, worst first, and say which are the asset's, the light's and the renderer's.

**A piece of work is done when it stands beside its target and the differences are listed.** Passing gate one alone is half done.

**Every picture says which it is**, in the image and in the file name: `target_`, `cycles_` or `engine_`. A Blender picture is never shown as the game. EEVEE is for working quickly, and is not evidence for either gate.

## Where surfaces come from

**Scanned materials and models come first**, under an open licence, for ground, bark, wood, mud, sand, stone, leaves and plaster. [Poly Haven](https://polyhaven.com) and [ambientCG](https://ambientcg.com) are the first places to look. CC0 and CC BY are allowed for anything, and MIT, Apache-2.0 and BSD for models, rigs and data. The [asset-sourcing skill](../.agents/skills/asset-sourcing/SKILL.md) has the rules, and says where the notices live.

**Work by hand goes on top**, for what belongs only here: wall courses and the marks of the hands that smoothed them, stitched raffia, carved doors, cloth, painted walls, hair and faces. We found no open scans of those.

- Build the hand-made part to stand beside the scan. If you can tell which is which, the hand-made part is not finished.
- A scan brings its own light and its own country. Remove shading that is baked into its colour, and check the plant or the stone belongs on this coast.
- Set its overall colour by the [palettes](#palettes). Keep its variation.
- Blender is the tool for all of it.

## The idea: the band and the grid

Each place is built from one shape, because of how people there really built. This is what should make a frame ours at a glance.

**The village is made of bands.** This coast gives us the idea twice. Yoruba *aṣọ-òkè* is narrow woven strips stitched into a whole cloth ([V&A](https://www.vam.ac.uk/articles/cloth-of-a-continent-africa-fashion)). And in Benin, earth walls were raised in counted courses: up to four for most people, five to nine for the palace ([Bright Continent](https://access.thebrightcontinent.org/items/show/2)). It holds for everything they make: walls rise in courses, thatch lies in layers, mats, baskets and fences are woven, paths wear in ribbons. Each band differs slightly from the next, and the joins show.

**Lisbon is made of grids.** Tile, dressed stone, window bays, ledgers, rigging, maps. Each unit is square and repeats, and age is what breaks it.

**The return combines them.** When the hero builds his own town, the player's choices mix band and grid. A town's look then shows what kind of place it is becoming. Design nothing for this yet, but keep both kits on the same scale so they can meet.

The same red clay links the two places. In the village it is the ground and the walls. In Lisbon it appears only in the roofs, out of the boy's reach.

## Shape

**Build from measurements.** Take sizes, thicknesses, slopes and sags from photographs, surveys and museum records, and say which. Do not enlarge, thicken, tilt or round anything to give it character. Real buildings of earth and palm have more character than we could invent.

| | Village | Lisbon |
| --- | --- | --- |
| Unit | The band: wall courses 40–60 cm high, thatch layers 15–25 cm, cloth strips 10 cm | The square, about 14 cm (tile) to 60 cm (stone) |
| Plan | Rooms around open courts, with rounded corners | Rectangular, shared walls, stairs |
| Outline | Low and wide. The roof is steep enough to shed heavy rain, 40–50°, and reaches past the wall to make a veranda | Tall and narrow. Façades 2.5–3 times as high as wide |
| Edges | Worn round, radius 3–8 cm, with chips and exposed straw | Chipped, radius 0.5–2 cm. Verticals plumb within 2°, horizontals may sag |
| Lean and sag | Walls thin as they rise, 1–3° inward; ridges sag up to 1.5% of their length | Floors overhang; roof lines sag 1–2% |
| Space between | Swept yards, shade trees, curving paths, forest behind | Street width at most a third of building height |
| Repetition | No two neighbouring bands the same height | Regular rhythm with one odd element per façade |

All starting values, to be replaced by measured ones.

**Detail exists at every distance.** Work from silhouette to large forms to small ones to surface, and finish all four. At 1 m the player should see fibres in the straw, grit in the clay and pores in the skin. At 100 m the same wall should still vary from one end to the other.

**Things are used.** Every object has been carried, mended, leaned on, rained on or swept around. Decide who did that and where it shows. Wear is what tells a player that people live here.

### People

- **Real proportions.** Take height, head size, hands and feet from measured tables for the person's age, build and region. An adult is about 7.5 heads tall and an eight-year-old between 6 and 6.5. Hands and feet are life-size.
- **Real faces.** Build each face from several photographs of real people from named regions. It must never be a real person's likeness, private or public, and that includes actors and musicians. Real faces are uneven. Give no two family members the same head with a new texture.
- **The boy keeps his face.** The owner likes the face of the first model of him. The realistic boy is that same boy.
- **Mouths are built, not painted.** Teeth are separate, slightly uneven and right for the person's age: at eight, big new front teeth beside small milk teeth, perhaps with a gap. They sit in gums, shine because they are wet, are never pure white, and have real darkness behind them. **Judge every speaking character smiling as well as neutral**, close up, in both gates.
- **Skin is not a colour.** It has pores, fine hair, oil, veins, scars and a thin wet line at the eye. See [skin](#skin).
- **Hair is strands.** Model partings, edges and regrowth as they really grow. [Code My Crown](https://www.unilever.com/files/code-my-crown-dove-unilever-guide.pdf), a free guide to modelling Black hair for games, is required reading before starting any hair. Check its licence before using any of its files.
- **Each main character is recognisable in solid black**, by posture, hair, cloth and what they carry. Test the elder, mum, dad and the boy side by side.
- **Everyone is an individual.** At least four clearly different skin tones among any ten villagers, and different ages, builds and dress.
- **Lisbon is not all white.** In the surviving painting of the city's main street, the Rua Nova dos Mercadores, "many of the figures are of African origin" ([The Art Newspaper](https://www.theartnewspaper.com/2016/04/12/the-worlds-richest-street-roger-crowley-on-the-cosmopolitan-culture-of-renaissance-lisbon)). The street was known for merchants, musicians, sellers, courtiers, knights and enslaved people ([QMUL](https://www.qmul.ac.uk/news/latest-news/2017/items/new-exhibition-sheds-light-on-renaissance-lisbon.html)). Crowds must show Black Lisboetas, in more than one role.

## Palettes

Hex values are **sRGB base colour** (albedo), with no light or shadow in them. **Each is the average of a whole surface, not a flat fill.** Within one wall, let lightness wander by about 8 L* either way and let hue and dampness move with it (starting value). A scan should land within 5 L* of the row it stands for, after you remove its shading. `L*` is CIE lightness from 0 to 100, computed from the hex. Everything stays inside the sRGB range Filament gives for non-metals, 30–240 per channel in its tolerant range ([Filament](https://google.github.io/filament/Filament.md.html)), except where noted.

### Village

| Use | Hex | L* | Notes |
| --- | --- | --- | --- |
| Sunlit laterite wall | `#B8694A` | 53 | The default wall |
| Burnished earth | `#94492F` | 40 | Lower walls, floors, thresholds. Smooth, roughness 0.35–0.5 |
| Wet laterite | `#7A3B2A` | 33 | In the rains, and at wall bases all year |
| Mangrove mud | `#4B4744` | 30 | Creek banks at low tide. Grey, never red. Very smooth when wet. |
| Path dust | `#C98F66` | 64 | The ground people walk on |
| Beach sand | `#D9BE94` | 78 | Barrier beaches |
| New palm thatch | `#C9A35C` | 69 | |
| Old thatch | `#8C7A5E` | 52 | Greys with age; mix the two in every roof |
| Timber | `#5E4534` | 32 | |
| Palms | `#5F7F3A` | 49 | |
| Undergrowth | `#3F5E34` | 37 | |
| Forest wall | `#2E4A2F` | 29 | The dark backdrop behind the village |
| New growth | `#9DB04A` | 69 | Also the colour of leaves lit from behind |
| Creek water | `#5C5A3C` | 38 | Brown, still, full of sky |
| Lagoon | `#3E7C78` | 48 | Open water |
| Surf | `#5E7F78` | 51 | Grey-green; blue only far out |
| Undyed cotton | `#E4D8BE` | 87 | The lightest thing in the village |
| Deep indigo | `#26304F` | 20 | The darkest cloth |
| Washed indigo | `#4A6288` | 41 | |
| Red-dyed cloth | `#8A2F2B` | 33 | Accent. Nearly the colour of blood, so never on people who fight |
| Yellow | `#D9A02E` | 70 | Accent, under 5% of a frame |
| Brass | `#C99A45` | 67 | Metal: base colour is its reflection colour |

- **Blue belongs to cloth.** In daylight, no wall, door or prop in the village is blue. The sky, the water and what people wear are.
- **Pattern lives in cloth, mats, baskets, carved wood and combed earth.** It is never added to a wall because the wall looked empty.
- **No whitewash and no blue-and-white tile.** Those say Lisbon.

### Lisbon

| Use | Hex | L* | Notes |
| --- | --- | --- | --- |
| Limewash | `#E6E0D2` | 89 | The default wall |
| Limestone, clean | `#D3C8B6` | 81 | Doors, stairs, churches. *Lioz* is generally ivory, from light grey to rosy ([Wikipedia](https://en.wikipedia.org/wiki/Lioz)) |
| Limestone, worn | `#A9A293` | 67 | Ground and steps |
| Ochre wash | `#D2A65C` | 71 | One façade in five |
| Rose wash | `#CB9485` | 66 | One façade in eight |
| Roof tile | `#B4623F` | 50 | |
| Old roof tile | `#8E5A45` | 44 | |
| Rough cobble | `#6E6A66` | 45 | Irregular, not patterned |
| Green paint | `#3F5B4C` | 36 | Shutters and doors |
| Wet timber | `#4A4540` | 30 | Docks |
| Tile white | `#ECE8DC` | 92 | |
| Tile cobalt | `#2F5597` | 37 | |
| Tile yellow | `#D8AE3C` | 73 | |
| Tile green | `#4F8263` | 50 | |
| River | `#4F7F9A` | 51 | |
| Black wool | `#2A2B31` | 18 | The darkest thing in Lisbon |
| Crimson | `#8C2636` | 32 | Church and wealth. Never on people who fight |
| Sail | `#D9D0BB` | 84 | |

- **Tiles are blue, yellow, green and white.** Blue-and-white alone became dominant only late in the 17th century ([Wikipedia](https://en.wikipedia.org/wiki/Azulejo)).
- **No black-and-white wave pavements.** *Calçada portuguesa* dates from the 1840s ([Wikipedia](https://en.wikipedia.org/wiki/Portuguese_pavement)).
- Almost everything built is pale and grey-cream. Colour comes from roofs, tiles, cloth and the river.

### Skin

Average albedos, placed inside the range of the [Monk Skin Tone Scale](https://en.wikipedia.org/wiki/Monk_Skin_Tone_Scale), steps 07 to 10. Starting values:

| Character | Hex | L* |
| --- | --- | --- |
| Mum | `#7D5038` | 39 |
| The boy | `#6B4430` | 33 |
| Dad | `#583828` | 27 |
| The elder | `#4A3026` | 23 |

- **Set the average from these values, not from a photograph.** A 2026 study of about 19,800 renders found the error from photo-derived colour grew from 12 to 49 degrees (ITA) between the lightest and darkest classes ([arXiv 2604.02055](https://arxiv.org/abs/2604.02055)). Scans and photographs give the pattern: pores, creases, veins, marks.
- Skin is not one colour. Lips, palms, soles, knuckles, nose and ears each shift hue. Palms and soles are lighter.
- Roughness matters more than colour on dark skin. Forehead, nose, cheekbones and lips 0.35–0.45; cheeks and neck 0.5–0.6; then break it with pores and sweat.
- Light passes through ears, nostrils and fingers. How far it travels is set per character, because scattering tuned on lighter skin makes darker skin chalky.

**The red-wall trap.** The boy's skin (L* 33, hue 53°) and a burnished wall (L* 40, hue 45°) are nearly the same colour. A face in front of one disappears. Keep burnished earth below waist height, keep path and walls light, and put cream cloth, sky or lit thatch behind any face that speaks.

## Light

Nigeria's coast lies between about 4.3° and 6.5° north; we used 5°. Lisbon is 38.7° north. We computed sun angles from latitude and date:

| | Village, 5°N | Lisbon |
| --- | --- | --- |
| Noon sun height, December / equinox / June | 62° / 85° / 72° | 28° / 51° / 75° |
| Noon shadow of a 1 m post | 0.54 / 0.09 / 0.33 m | 1.89 / 0.80 / 0.27 m |
| Sun between 0 and 10° | about 40–44 min | about 51–63 min |
| Civil twilight | about 25 min | about 31–37 min |

So the village's noon sun is always high, never below 62° and close to overhead for about half the year. It bounces up off the red ground, and night arrives quickly. Lisbon light comes from the side for most of the year, and dusk lingers. Use this: **village shadows are pools; Lisbon shadows are stripes.**

### The light is physical

- **One sun and one sky light everything.** The sky the player sees is the sky that lights the ground. Shade is filled by that sky and by sunlight that has bounced off red earth, not by a colour someone chose.
- **Brightness is in real units**, and the camera's exposure turns it into a picture. Noon sun is about 450,000 times brighter than moonlight, and the frame has to carry both.
- **One curve turns light into a picture,** in Blender and in the engine: [AgX with Medium High Contrast](engine-steps.md#one-curve-for-every-picture). Two pictures made through different curves cannot be compared.
- **Highlights keep their range.** The sun, fire, wet mud and brass are far brighter than white paper. On an HDR screen they should be, and on a standard screen they should roll off gently.
- **Do not flatten the light to make it easier.** Outdoors at noon, sun and sky together give about five times the light of open shade, computed from [Filament](https://google.github.io/filament/Filament.md.html)'s measured 105,000 lux of sun and 25,000 of sky. Photographers live with that, using exposure, placement and bounce. So do we.

### How to read the tables

- *Sun* is the light on a surface that faces it. **Computed** from sun height with a clear-sky extinction of 0.21, using the [IES daylight model](https://www.brikbase.org/sites/default/files/ies_027.pdf). Haze and cloud take it lower. The village's noon is set lower already, for a humid coast with thin cloud.
- *Sky* is light from the whole sky on open ground. Starting values.
- *Exposure* is EV100. We set it so that the approved sky looks as approved, then check that sunlit pale cloth and dry clay keep their detail. The village's golden hour is set this way. **Its noon is a starting value** until the noon picture of the new sky confirms it. The other rows are still **computed** the old way, for a surface in the key light, from lux = 2.5 × 2^EV and rounded.
- *Sun colour*, *sky* and *haze* are how they look on screen. **The owner likes the sky in our Blender pictures, and these are its colours**, so a new sky has to match them.
- *Visibility* is where haze hides 98% of contrast. Fog density is 3.912 divided by that distance.

### Village

| | Dawn | Noon | **Golden hour** (the slice) | Night |
| --- | --- | --- | --- | --- |
| Sun height | 4° | 64°; 85° in March and October | 8° | Moon 45° |
| Sun | 9,500 lux | 90,000 lux | 30,000 lux | 0.2 lux |
| Sky | 4,000 lux | 28,000 lux | 6,000 lux | Starlight |
| Exposure | 11.5 | 13.9, to confirm | 12.1 | −1; 4 beside a fire |
| Sun colour | `#FFC9A0` | `#FFF4E2` | `#FFB066` | `#9DB4D8` |
| Sky overhead | `#8FA6B8` | `#5E93C4` | `#6C86AE` | `#141B33` |
| Sky at horizon | `#F2D3B8` | `#DCE3DE` | `#FFCF8A` | `#2B3350` |
| Clouds | Pink-grey | `#F2F3EE` | `#F4C79C` | Dark, edged by the moon |
| Haze | `#DCC9B8` | `#DCE3DE` | `#EDB987` | `#1E2740` |
| Visibility | 400 m, in low layers | 6 km | 2 km | 3 km |
| Local light | Cooking fires | None | First fires, `#FF9A45` | Fires, `#FF9A45` |
| Feeling | Smoke, cool blue, quiet | Heat; people under trees | Home | Stories; faces lit from below |

**The Landing is a little later than golden hour here.** Its target has the sun at 5°, so use 14,600 lux of sun, 3,160 of sky and EV 10.2 ([how we got them](engine-steps.md#the-landings-light)).

These rows are for the early dry season, when the slice is set. Clouds should cover a third to half of the sky. For rain and harmattan, use [the seasons](#the-seasons).

### Lisbon

| | Dawn | Noon | Golden hour | Night |
| --- | --- | --- | --- | --- |
| Sun height | 4° | 51°, or 28° in winter | 8° | Moon 40° |
| Sun | 9,500 lux | 97,000 lux; 82,000 in winter | 30,000 lux | 0.2 lux |
| Sky | 4,000 lux | 18,000 lux | 6,000 lux | Starlight |
| Exposure | 11.5 | 15 | 13 | −1; 4 by a lantern |
| Sun colour | `#FFD8BE` | `#FFF8EE` | `#FFC07A` | `#A9BEDC` |
| Sky overhead | `#8DA9C6` | `#3F7FC0` | `#5B80B8` | `#111A2E` |
| Sky at horizon | `#E9DCD6` | `#C3DAE8` | `#F6CDA6` | `#26334A` |
| Haze | `#CBD3DA`, on the river | `#C3DAE8` | `#D9C2B4` | `#1C2740` |
| Visibility | 600 m over water | 20 km | 8 km | 8 km |
| Local light | Bakeries | None | Windows, `#FFB45E` | Lanterns, `#FFB45E` |
| Feeling | Bells, river mist | Glare, hard edges | Rooftops on fire, streets already blue | Small lights, long stairs |

### Lighting people

What film lighting says about dark skin:

- **Highlights shape it.** Pixar's team on *Soul* found darker skin needed more specularity to shape a face, and that accurate specular response was "80% of the work" ([RenderMan](https://renderman.pixar.com/stories/cinematography-with-soul)).
- **Do not simply add light.** The same team found it had been over-exposing darker skin by as much as ¾ of a stop.
- **Use large, soft sources.** *Insecure*'s cinematographer bounces light off white boards rather than pointing a lamp at a face ([Mic](https://mic.com/articles/184244/keeping-insecure-lit-hbo-cinematographer-ava-berkofsky-on-properly-lighting-black-faces)).

What we do with it, in this order:

1. **Move the person, or the camera.** A speaker stands where a photographer would put them: at the edge of a veranda, beside a sunlit wall, near a fire.
2. **Give the skin something large and bright to reflect:** sky, a sunlit wall, cream cloth, a fire.
3. **Expose for the face** when the face is the subject, and let the sky go bright.
4. **Only then add light**, as a film crew would with a white board: large, soft, from a direction where light could come from, and at most one stop. A player should never be able to point at it.
5. Judge the face in greyscale. If the planes of the cheek and brow vanish, change the reflections and the roughness map before touching brightness or skin colour.

## Composition and movement

- **One focus.** The strongest contrast in the frame sits on the thing that matters.
- **Three layers.** A foreground, a readable middle, and distance that fades into the air.
- **Every place needs a landmark** that can be recognised from 200 m by its outline: the great silk-cotton tree, the elder's roof, the cathedral towers.
- **One wind.** Leaves, grass, cloth, smoke, dust and water read the same direction and gusts. *Ghost of Tsushima* made it a goal that everything moves, from one global wind ([PlayStation Blog](https://blog.playstation.com/2021/01/12/how-stunning-visual-effects-bring-ghost-of-tsushima-to-life/)).
- **Pattern gets attention.** Plain surfaces surround patterned ones. A patterned cloth against a patterned wall loses both.
- **The camera is a camera.** Play at the equivalent of 28–40 mm and talk at 50–85 mm. Exposure takes a moment to adjust when you walk out of a dark room. Focus is shallow only in conversation. No dirt, streaks or drops on the lens.
- **The world answers.** Grass bends, mud keeps a footprint, dust rises, cloth gets wet, water ripples, pots break, and things can be picked up and put down. A place that looks real and does not react stops looking real.

## Violence

The game is for adults. Fights are violent, with visible blood and gore, and they have to be worth looking at.

**The world stays warm, and the harm is exact.** Nothing turns grey when a fight begins. Light, haze and palette stay as they were, and blood is the only deep red in the frame. The shock comes from that contrast.

There are two ways to get this wrong:

| It turns | Because | So |
| --- | --- | --- |
| **Cute** | Blood sprays like confetti, bodies bounce, nobody minds | Give bodies weight, let marks stay, and let people react |
| **Grimy** | Brown grading, dirt on everything, wounds shown for their own sake | Keep the light as it was, keep faces readable, and cut away sooner |

### Blood follows the blow

Blood behaves as blood does. A swung blade throws **a curved line of drops along its path**, a stab wells and runs, a blunt hit spatters little, and only a gunshot makes a fine mist. A still frame should show which way the blow went. There is less of it than films suggest, and it goes on running after the blow.

**Where it falls tells you where you are.** We compared fresh blood with each surface. ΔE is total colour difference (CIE76), and the second number is how much darker (−) or lighter (+) the blood is in L*.

| Surface | ΔE | L* | What it means |
| --- | --- | --- | --- |
| Undyed cotton | 77 | −57 | The loudest place for blood in the village |
| Lisbon limewash | 81 | −59 | It stays on the wall and accuses |
| Path dust | 47 | −34 | Reads clearly; stage fights here |
| Deep indigo | 69 | +10 | Reads as redness and shine, not as darkness |
| Laterite wall | 31 | −23 | Quiet |
| Burnished earth | 22 | −10 | Nearly invisible |

In the village the ground drinks the blood. In Lisbon the stone keeps it. Use that in the story as well as in the lighting.

### Colour and drying

| State | Base colour | Roughness | When |
| --- | --- | --- | --- |
| Fresh | `#8E1218` | 0.15–0.25 | First 30 s |
| Pooled | `#6A0D12` | 0.1–0.2 | While deep and wet |
| Dried | `#64302A` | 0.6–0.8 | After about 2 min |
| Old | `#573A2E` | 0.9 | Until washed or faded |

- **Drying means duller and browner, not blacker.** A study of bloodstains over 60 days found chroma fell and hue shifted with age, while lightness hardly changed in the first day ([2021 study](https://pmc.ncbi.nlm.nih.gov/articles/PMC8540217)). Real drying takes hours; we compress it to minutes.
- **Shine is what says "wet".** Lose the shine before the colour.
- Fresh and pooled blood go below the usual floor of 30 in green and blue, on purpose.
- **In deep shade blood goes nearly black**, as it does in life. It then reads by its shine, so a wet mark always needs something bright to reflect.

| On | It should |
| --- | --- |
| **Dark skin** | Show by shine and by redness, because fresh blood is as dark as the skin: 3 L* darker than the hero's, 7 lighter than the elder's. Every wet mark needs a highlight. Dried blood is subtle, so let it go matte and show its edge. Never brighten it to compensate. |
| **Light skin** | Show by darkness, 58–62 L* below the skin. It is loud, so use less. |
| **Cloth** | Soak in and spread along the weave, with a dark edge. On cotton it goes brown; on indigo it turns the blue almost black. |
| **Earth** | Lose its shine within 10 s and become a dark, damp patch close to `#7A3B2A` |
| **Stone and tile** | Bead, run down, and follow the joints of the grid |
| **Leaves** | Sit in separate drops and drip |
| **Water** | Open into a cloud, around `#7E3A3A`, drift with the current and vanish in 4–8 s. *Ghost of Tsushima* did this ([PlayStation Blog](https://blog.playstation.com/2021/01/12/how-stunning-visual-effects-bring-ghost-of-tsushima-to-life/)). |

Marks on people stay until they wash, it rains, or a day passes. Marks on the ground stay while the player can see them, and at least ten minutes. Washing in the river should be something the player can do.

### Wounds

- **Wounds are right, and brief.** Shape, depth and colour come from medical references, checked before the first one is finished. Inside a cut are a dark recess, near `#5A0E14`, and wet flesh, near `#B5443C`. On dark skin the torn edge is *lighter* than the skin around it, near `#C98A78`; on light skin it is darker. The camera does not linger.
- **Bone (`#E2D3B4`) is rare.** It marks the worst thing that happens in a fight.
- **Bruises on dark skin** are less obvious and may look purple, dark brown or black ([Medical News Today](https://www.medicalnewstoday.com/articles/326260.php)). Show them mostly with swelling and shine.
- A wound changes how someone moves. If the animation does not change, the wound is decoration.

| Weapon | How it reads |
| --- | --- |
| Fists | Dust knocked from cloth, sweat, a split lip, swelling. Blood comes late. |
| Spear | A narrow, deep wound. A thin ribbon when it is pulled out. |
| Bow | The arrow stays in, and the stain spreads around it. |
| Blade | A long arc, one ribbon, an open line. |
| Gun | A flash, then white smoke. A small wound in front and a larger spray behind. |
| Cannon | Earth, timber and stone thrown up; bodies moved. The ground is scarred. |
| The player's machines | The working parts are visible, so the player sees why it hurts. |

**Smoke is the signature of the gun years.** Black powder leaves thick white smoke that hangs, hides the field and drifts with the one wind. After a volley the frame goes pale; then figures step out of it. At night, a matchlock's burning match [glows before the shot](https://en.wikipedia.org/wiki/Matchlock), which warns the player and looks beautiful.

### Making a hit land

- **Hold the moment.** Freeze attacker and target together on the frame of contact: 50 ms for a light hit, 100 for a heavy one, 160 for a killing blow. *God of War* (2018) snaps the target into its hit pose and [holds both in that first frame](https://blog.playstation.com/2022/10/04/game-developers-explain-what-makes-god-of-war-2018s-combat-tick/). The times are our starting values.
- **Pose first, effects second.** A strong reaction pose must read with blood switched off.
- **Little camera shake.** The same article says *God of War* reduced shake to keep targets readable. Ours turns at most 1°, for at most 0.2 s, and only on heavy hits.
- **Stand further back than in conversation.** The whole body of the hero and of the nearest three enemies should fit.
- Never cover the screen with blood, a red border or a grey filter. Show injury on the body.

### Limits we recommend

1. **No gore is done to a child or by one.** The [brief](brief.md#how-we-treat-the-subject) already says this. Children have no wounds, blood masks or cut models at all, so it cannot happen by accident.
2. **The suffering of enslaved people is never spectacle or reward.** Show faces, sound and aftermath, not gore.
3. **Dead people are people.** No comic ragdolls and no trophies. Someone may come for the body.
4. **Players can turn it down.** Offer full, reduced and no gore, and a switch for camera shake.

## The Nigerian coast

The owner has decided that the hero's village stands on the Nigerian coast. This section covers it and its landscape. [The other peoples](#telling-the-peoples-apart) come after it.

### What is settled

**The village sits between forest and water.** Walking from inland to the sea, the player crosses four grounds, each with its own colour. This is the strongest map the place can have, and no signpost is needed:

| Ground | Colour | What grows and what is built |
| --- | --- | --- |
| **Rainforest edge** | Green-black shade, `#2E4A2F` | Tall buttressed trees, oil palm, yam plots in clearings. It closes the view. |
| **The red bank** | `#C98F66` and `#B8694A` | The village: earth houses, courtyards, shade trees |
| **The creek** | Grey mud `#4B4744`, brown water `#5C5A3C` | Mangrove on stilt roots, raffia, canoes, landing stages, fish traps |
| **The barrier beach** | Pale sand `#D9BE94`, grey-green surf `#5E7F78` | Low creepers and driftwood, very open, loud |

The Niger Delta's zones run in this order, from lowland rainforest through freshwater swamp and mangrove to coastal barrier islands ([Wikipedia](https://en.wikipedia.org/wiki/Niger_Delta_swamp_forests)). One soil study near Owerri, seen only as a search extract, gives the red earth as Munsell 2.5YR 3/2 to 5/8. Our reds sit in that hue.

**The buildings are made in courses.** See [the band and the grid](#the-idea-the-band-and-the-grid). Walls are thick at the base and thin as they rise.

**Roofs are palm leaf.** Near the coast, raffia palm leaves were the usual roofing ([Wikipedia](https://en.wikipedia.org/wiki/Yoruba_architecture)). They are layered, deep at the eaves and steep enough to shed heavy rain.

**The rain court is the picture to build first.** Yoruba and Benin houses gather around open courts whose roofs slope inward and drain the rain ([Folárànmí and Adémúlẹyá](https://africa.ufl.edu/?p=8146), [Wikipedia](https://en.wikipedia.org/wiki/Yoruba_architecture)). Put the elder's court there: a dim ring of red wall and gold thatch, with one shaft of light in the middle. In the rains, the shaft becomes a curtain of water.

**Cloth is cotton, joined from strips, white and indigo.** Dapper's 17th-century report describes Benin cloths of three or four joined breadths, dyed blue or striped in blue and white ([African History Extra](https://www.africanhistoryextra.com/p/the-textile-industry-of-pre-colonial)). Cotton cloth was already for sale at a market on the Forcados River in the 1490s, by the same account. That is the best evidence we have for any part of the look.

### Never on this coast

These are wrong for the home village and its coast. Further inland, drier country may allow the first two rows.

| Wrong here | Why |
| --- | --- |
| Baobabs, acacias, dry grassland, dust plains, lions, giraffes, zebras | That is savanna. The danger here comes from forest and water: think leopard, crocodile, python. |
| Sahelian mud-brick, projecting beams, flat roofs | Built for a dry climate |
| Zinc roofs, painted cement, plastic | Modern. Most reference photographs have them. |

Use oil palm, raffia, mangrove, silk-cotton, iroko, yam, plantain and kola. Have the asset research confirm each species.

### Out of period, by default

Leave these out unless one makes the game better; then say why.

| Out of period | Why |
| --- | --- |
| Coconut palms | Europeans brought them to Africa's Atlantic coast ([Gunn et al., 2011](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0021143)) |
| Maize, cassava, tomato, chilli, tobacco | American crops |
| Nypa palm, water hyacinth | Nypa was [introduced](https://iucngisd.org/gisd/pdf.php?sc=1838), at Calabar in 1906; hyacinth is South American. Photographs show both. |
| Wax print, bright modern kente | Wax print spread from the late 19th century (V&A, above); kente is Ghanaian |

### The seasons

Lagos averages about 3 hours of sun a day in July and 5.5 to 6 in January and February ([Climates to Travel](https://climatestotravel.com/climate/nigeria/lagos)). So even in the dry months cloud covers the sun about half the time. **This is a cloudy, wet, shining coast, not a land of endless sunshine.** Village skies always have cloud in them.

| Season | When | Sky | Light | Visibility | What changes |
| --- | --- | --- | --- | --- | --- |
| **Rains** | April to July, September and October | `#A9B4B8`; squall lines `#4E5C66` | Soft, from the whole sky, `#E8EDEA`, with almost no sun | 1.5 km; 300 m in rain | Earth darkens to `#7A3B2A`. Puddles mirror the sky. Everything shines and drips. |
| **Short break** | Two or three weeks around August | Low cloud with gaps | As the rains, with brief sun | 3 km | Washing dries, people travel |
| **Early dry season** (the slice) | November and December | Tall clouds, clear between | The tables above | Tables above | Greenest leaves, washed air, best sunsets |
| **Harmattan** | Spells between December and February | Milky, `#CDBFA8` | White disc of a sun, `#FFE0B0`, with weak shadows | 800 m | Haze `#D8C3A5`, dust on leaves |

- Harmattan reaches Lagos less often than the north, by the same source. When it comes it is thick: an event in January 2000 had an aerosol optical thickness of 1.5–2.5 over the Gulf of Guinea ([NRL](https://webarchive.library.unt.edu/eot2008/20080916011718/http://www.nrlmry.navy.mil/aerosol/Case_studies/20000130_ivorycoast)). Use it for days that should feel strange.
- **The rains give the best light for faces.** The whole sky becomes one large soft source, which is what dark skin needs.
- Wet surfaces are part of the look. Every ground and wall material needs a wet version: darker and smoother.

### The ship cannot simply sit on the beach

West Africa's surf beaches often forced large ships to anchor one to five miles out, with canoes crossing the surf ([African History Extra](https://www.africanhistoryextra.com/p/seafaring-trade-and-travel-in-the)). So the boy should see masts beyond the breakers and a boat on the sand. That is a better picture than a hull on a beach, and it makes getting aboard an adventure. The story research should confirm it.

## Telling the peoples apart

Three to five invented peoples live on and behind this coast and deal with each other. Letters stand in until the story research names them. **All of them build with the band, each in its own way.**

| | A: the hero's village | B | C | D | E, if needed |
| --- | --- | --- | --- | --- | --- |
| Home | The red bank | The creek | The rainforest | Drier country inland | The barrier beach |
| **Buildings** | **Stacked:** low, wide, heavy roof | **Lifted:** on legs, daylight beneath | **Pointed:** roof taller than it is wide | **Ringed:** round houses facing inward | **Swept:** one long ridge, high at both ends |
| **Person** | Cloth to the calf, load on the head | Cloth to the knee, wide hat, paddle | Narrow; hair or cap piled high, bow | Wide cloak, staff | Thick rolled waist, net on one shoulder |
| **Main cloth** | Blue and cream stripes | Cream `#E4D8BE` | Yellow `#D9A02E` | Charcoal `#33302E`, cream edge | Leaf green `#7E9A5B` |
| **Pattern** | Straight stripes | Diagonals | Zigzags | Rings and dots | Waves |
| **Daylight** | One shaft in a dim court | Ripples of light under the roofs | Green shade, small bright patches | Open sky, long shadows | Glare off pale sand |
| **Fires at night** | A glow inside courts | A row, doubled in the water | A few, veiled in smoke | One large, in the middle | One, high up |

All starting values. Square grids stay in Lisbon, and deep red stays with blood.

- **Outline first, then cloth, then pattern.** At 1440p a 5 m house is 39 pixels high from 200 m, a person 26 from 100 m, and a 10 cm strip of cloth 8 wide from 20 m. Halve these at 720p. Heavy rain leaves 7% of the contrast at 200 m (**computed**), so outline and fires must be enough alone.
- **Start with three or four.** Their main cloths stay at least ΔE 33 apart, even in a simple simulation of red-green colour blindness. Green lowers that to 27 (**computed**), so a fifth people must lean on its outline.
- **It is one world.** Light, seasons, thatch, swept earth and the quality of the work are the same for all.
- **Never separate peoples by skin tone, face or build,** and make none of them the sinister one.
- **Nobody wears a uniform.** About half of any group wears the main cloth, and border towns mix two outlines.

**Check it** with the settlements side by side, 160 pixels wide, in solid black and then with only their fires. Someone new should be able to sort them both ways. In full colour, they should still look like one game.

### Sharing models and textures

**What is traded is shared; what is made at home is different.** Pots, baskets, mats and canoes are the same models everywhere, which also shows the trade.

- **Shared by all:** ground, plants and scanned building materials; walls, posts, doors and floors; skeletons and animation; one set of cloth weaves, with patterns for each people.
- **Each people adds** a few roofs, wall or base pieces, one landmark, garment cuts, hair and hats, and one sheet of its own carving and trim.
- **Tint before adding a texture**, for dye, soil and age. Static copies of one mesh can each have their own tint and still draw together (**read** in the engine's `renderer.rs`). A skinned person is one draw each, whatever they wear.
- **An extra people must not add a pipeline**, and is loaded on the way there. Its share of memory comes from the [budgets](plan.md#targets).
- Distant fires are bright cards without shadows, so they work on WebGL2 too.

### Real cultures to draw from

Each people is invented and may blend several real cultures. An interesting game matters more than strict accuracy. **What must not happen is all of them blurring into one look.** Record what each took, and from where.

| Where | Cultures | Worth borrowing | What we found |
| --- | --- | --- | --- |
| Western lagoons | Ijebu, Awori, Ilaje and other Yoruba | Rain courts, carved posts, cloth trade, lagoon canoes | Good sources on courts and cloth |
| Benin and Forcados rivers | Edo, Itsekiri | Smooth red walls, joined blue-and-white cloth, brass | The best sources, but mostly about the court and city |
| Central and eastern delta | Ijaw and neighbours | Houses on stilts, mangrove poles, great canoes | Only general websites. Needs proper study. |
| Cross River and Calabar | Efik, Ibibio and neighbours | Decorated pottery with circles, spirals and lozenges | A [dissertation](https://drum.lib.umd.edu/bitstreams/047fa2d5-3911-4f17-a3e8-c13930320425/download) on Calabar terracottas of the 5th to 15th centuries |
| Inland | Tiv; Bamileke | Round huts in a ring; square houses under high conical roofs | Summaries only: [Tiv](https://www.encyclopedia.com/humanities/encyclopedias-almanacs-transcripts-and-maps/tiv), [Bamileke](https://macrothink.org/journal/index.php/ijch/article/view/24045) |

The swept roof has no source yet. Until the peoples are named, keep carving, cloth patterns, hair, beads, body marks, pots, canoes and signs in separate parts, marked **provisional** in the manifest.

- **Grooved walls mean rank.** In Benin, only the ruler and favoured chiefs may score their walls with horizontal grooves ([Bright Continent](https://access.thebrightcontinent.org/items/show/2)). Ordinary houses show their courses, not grooves.
- **Sacred things are never set dressing.** Healers, diviners and the old religions are a pillar of the game, so masks, shrines and medicines appear only with their real name, purpose and owner, after review. No skulls, bones or face paint to mean "Africa".
- Before final models are made, pay someone from each culture used to review the work.
- Evidence of ordinary houses before the 19th century is thin across West Africa ([Leeds African Studies](https://lucas.leeds.ac.uk/review/portuguese-style-and-luso-african-identity-precolonial-senegambia-sixteenth-nineteenth-centuries/)). We invent with care, and say so.

## Rules to check against a screenshot

Take the shot in the engine, at the game's normal camera, with the interface off. Put it beside its target. Thresholds are starting values.

| # | Rule | How to check |
| --- | --- | --- |
| 1 | Beside its target, someone new cannot find a difference you did not list. | Show them both. |
| 2 | You can name the place from a 160-pixel-wide thumbnail with no people in it. | Shrink it and ask someone. |
| 3 | The village has red-orange ground (hue 40–70°, chroma above 20) and gold above it. Lisbon has pale ground (chroma under 15) and red above it. | Average the bottom third and the roofs, in CIELAB. |
| 4 | No surface has one flat colour or one flat roughness, and no repeat can be found. | Look for the same mark twice. View the roughness alone. |
| 5 | Within 3 m, surfaces stay sharp at 1440p. | Look at 100%. |
| 6 | Every foot, pot and post is darker where it touches the ground, and has dirtied it or been dirtied. | Look at contact points. |
| 7 | Every object in sun casts a shadow of its own shape, leaves included. | Look. |
| 8 | Shade is coloured by the sky and by what is near it. Undyed cotton or limewash in open shade is bluer than in sun, and the underside of an eave is warmed by the ground. | Eyedropper, in CIELAB. |
| 9 | At golden hour, a wall in open shade is 1.5 to 3 stops darker than the same wall in sun. | Read the linear image, not the screen. |
| 10 | By day, under 2% of pixels are darker than L* 5 and under 2% are clipped white, not counting sun, fire and glints. | Histogram. |
| 11 | A face that matters differs from what is directly behind it by at least 15 L*. | Eyedropper on cheek and background. |
| 12 | In greyscale, the planes of brow, cheek and jaw can be read on all four family members. | Turn it grey. |
| 13 | No edge is a razor, no curve shows its polygons, and nothing in the village is ruler-straight for more than 2 m. | Look at outlines against the sky. |
| 14 | In a two-second clip, at least three kinds of thing move, all in one direction, and nothing shimmers. | Watch leaves, cloth and smoke, then edges. |
| 15 | The village looks wet and green, not dry: forest or water is in view, and nothing comes from the "never" list. | Check against [the list](#never-on-this-coast). |
| 16 | Nothing in the frame could be mistaken for another game's asset, a stock "tribal" kit or a modern object. | Ask, item by item. |

### In a fight

Take these from a still at the moment of contact and another ten seconds later.

| # | Rule | How to check |
| --- | --- | --- |
| V1 | Fresh blood in sun: hue 15–40°, chroma at least 45, L* 22–38. | Eyedropper, in CIELAB. |
| V2 | No blood is pink or orange, and blood in shade still shows a highlight while wet. | Eyedropper, in shade. |
| V3 | Fresh blood on skin has chroma at least 25 above the skin's, and a highlight. | Eyedropper on both. |
| V4 | Nothing else near the fighters is a deep red. Keep red cloth and crimson off them. | Look for hue 15–40° with chroma above 45 and L* below 38. |
| V5 | Blood covers under 3% of the frame in a normal exchange and under 10% at the worst moment. | Mask by V1's range. |
| V6 | The blood shows which way the blow went. | Ask someone who did not see the clip. |
| V7 | With blood switched off, you can still tell who was hit, where and how hard. | Render it both ways. |
| V8 | Sky and ground colours are within 3 L* of the same view before the fight, smoke aside. | Compare two stills. |
| V9 | Dirt and blood leave the face readable, and cover under 40% of the body. | Look. |
| V10 | Two minutes later, marks on the ground are still there and no longer shine. | Second still. |

A frame that breaks a rule on purpose can still be right. Say which rule and why in the pull request.

## Open for the owner

1. Is the band and the grid the idea to build on?
2. Which of the [target pictures](look-targets.md) should the first engine frame be judged against?
3. Three [limits on violence](#limits-we-recommend) are not in the brief yet. Yes or no to each:
   - Show the suffering of enslaved people only through faces, sound and aftermath, never gore?
   - Ban comic ragdolls and trophies taken from the dead?
   - Let players choose full, reduced or no gore, and switch off camera shake?
