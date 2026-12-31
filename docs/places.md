# The Meeting Shed and the Landing

The sets for the first two quests, next to the family home. `art/blender/shed.py`, `board.py`, `landing.py`, `craft.py` and [the current Landing](../art/blender/landing_real/layout.py) build them and explain each choice where it is made. This page holds what the rest of the game needs: the names to look for, what is true, what we made up, and how the creek should behave.

**The original models give the plan.** The game is [photoreal](art-direction.md), so every shape and surface here will be rebuilt: scanned earth, mud, wood and thatch first, then handwork on top. A rebuild starts from its [target picture](look-targets.md) and passes [both gates](art-direction.md#draw-the-target-then-match-it), Cycles and then our engine. The layout, sizes, story props, names and sources stay. The next section says what a rebuild must keep.

## What a rebuild must keep

The map uses metres east, north and up. The Shed is at (100, 124) and the Landing at (32, 92). The rebuilt Landing has its own local axes below.

**The Shed**

- It is 12.6 by 7.8 over the roof and its step, and 8.35 to the tip of the ridge. The hall is 5.0 wide between the low walls. Eaves poles are at 2.9.
- The west end is open from step to ridge and leans out. The ridge climbs toward it. The east end is round. This outline has to read in solid black from across the Square.
- Nine posts: eight round the hall, each with one family's mark, and the tall one at (-4.05, 0.16) with all nine, in order. The boy's family's post is the one beside the game. Nine worn hollows in the bench.
- A 15 cm step leads to the 30 cm platform. One level floor runs under the game, the drum and the people sitting on the front edge.
- The board is at (-5.25, -0.78), 0.69 by 0.19 by 0.07, on the west end of the platform. Its pits are 7.8 cm apart, and its seeds stand at the position `POSITION` in `board.py`, reached by legal play.
- From where the boy lies, (-5.34, -0.13) at 0.62 up, the whole board, both stools and the great tree 24 m south are in one frame. Nothing may stand between them.

**The Landing**

The approach in [target 01](look-targets.md) fixes the layout. The origin is `path_home`. In Blender, +Y looks down the path at bearing 238.5°, +X points right, and +Z points up. Convert (x, y, z) to (x, z, −y) for glTF. The local angles below turn anticlockwise from +X.

- The bank falls from the village's clay to half tide (−0.82 m). High tide stopped at −0.34 m. At Efiong's mooring the last 30 cm slope into the water at about four degrees.
- The boy starts at (0, 3.10). Dad sits at (−1.64, 5.66), just in front of the shelter's ridge post at (−1.18, 6.16). The ridge rises to 3.5 m and an adult stoops under the ragged eave. Keep the approach clear.
- The 2.55 m log lies at (−4.75, 16.9), turned 9°. Its seats are 0.98 m apart. Keep open water and the sunset at bearing 247° visible past the trap.
- The spear lies across two forks at (−1.91, 8.65), turned −4°, 0.64 m above the clay. The one dead straight line in the net and a pale round butt at its right end give the spear away.
- The trap at (8.4, 23.8) opens towards the creek. Its door slides straight up. The short trunk near Dad is too small for a man.
- The wide picture looks past the stake at (4.29, 7.04). The waterline picture looks across the stake at (−0.34, 24.33) beside Efiong's bow. Both belong to the same model, tide and sun.

| Canoe | Centre (m) | Turn | Length (m) | What to look for |
| --- | --- | --- | --- | --- |
| Long | (3.85, 12.25) | −84° | 9.4 | Three seats, near end tied off |
| Dad | (−2.79, 27.91) | −65° | 5.7 | Nets inside, nose up the bank |
| Efiong | (2.95, 22.92) | 151° | 6.3 | Black and new, afloat |
| Little | (9.23, 17.67) | −24° | 3.7 | Old, by the roots |
| Mended | (−6, 5) | 50° | 5.2 | Overturned, split sewn shut |

**What the old budgets forced.** None of this is design. Do it properly.

- Everything shares three 2K sheets at 512 texels a metre, in strips. That is why posts, stools, log and poles have the same grain, and why the clay turns to mud along the ground's half-metre squares.
- Footprints, crab holes, chips, drag marks and the tide line are flat pieces laid on the ground. They should be pressed into it.
- Nets are sheets with holes in the texture. The one over the spear had 600 triangles, so its folds are wide. It should be cord, and heavier where it heaps up.
- The waterline has corners every half metre, because the ground does.
- Canoes are 17 points round and have no tool marks in their outline. The log's broken end has 15 splinters, all simple spikes.
- Thatch is stepped layers with a painted edge. Lashings are a few turns of flat rope.
- Seeds are 90 triangles each. The board is seen from 40 cm, and deserves far more.

## Names in the models

Every place is an empty node. Props face along local +X. In a rebuilt place, a person faces local +Z with +Y up in glTF. The origin is on the ground directly below the pelvis, including for a seated pose. Fit the character to that node with the identity transform. A seat records its height above the ground in `extras.seat_height_m`.

The Landing follows this convention at `dad_carve`, `dad_kneel`, `seat_dad`, `seat_boy` and `path_home`. All three seated poses have a height of 0.41 m. The earlier models still use the prop convention for people.

| Model | Nodes |
| --- | --- |
| `shed_lod*.glb` | `board` (stand `board.glb` here), `seat_etebom`, `seat_nkoyo`, `lie_boy`, `drum_strike`, `step_top` |
| `board.glb` | `pit_01` to `pit_12`, anticlockwise from Etebom's left, the end nearest the boy; `store_etebom`, `store_nkoyo`; 48 loose seeds, `seed_01` to `seed_48`, of which the twelfth is called `the_seed` and leaves the board |
| `landing_lod*.glb` | `dad_carve`, `dad_kneel`, `seat_dad`, `seat_boy`, `path_home`, `under_net`, `mooring_efiong`, `mooring_dad`, `mooring_long`, `mooring_mended`, `mooring_little`; the mesh `trap_door` slides up from its own origin |

In the original model, `landing_ground` has a second vertex colour, `wet` (`COLOR_1` in glTF), for the engine's ground blend: red is how wet the ground is, green how much of it is mud and not clay, blue how far feet and keels have worked it. The rebuilt Landing shares [one mask texture](engine-steps.md#the-grounds-masks-and-layers) across 80 four-metre tiles. Red is wetness, green silt, blue wear and alpha standing water. The tile on the path keeps the name `landing_ground`. The other names end in column and row.

### What moves in the Square

Use [the Square build](../art/readme.md#the-square). Put its origin at the Shed, (100, 124) on the village map. Local glTF coordinates below are metres east, up and south. The same names work at all four levels. Grey figures appear only in Cycles. These are handles for animation. The simulation decides who may use them.

| Node | Action | Pivot and rest |
| --- | --- | --- |
| `board` | Carry the game, pits and all | Under the board at (−5.25, 0.30, 0.78). The long axis points south. |
| `pit_01` to `pit_12`, `store_etebom`, `store_nkoyo` | Sow or take seeds | Local to the board, at the rim of each hollow. |
| `seed_01` to `seed_48` | Pick up one seed | Each turns about its centre and starts inside its pit or store. Number 12 is `the_seed`, the banded sea bean in pit 2. |
| `stool_etebom`, `stool_nkoyo` | Sit, drag or tip | At the feet on the platform. The `seat_etebom` and `seat_nkoyo` anchors are at 0.30 m. Their seats rise 0.27 and 0.31 m above that. |
| `stool_guest`, `stool_low` | Lift or sit | At the feet on the north side of the game. |
| `drum`, `drum_beater` | Strike the lip or carry the beater | The log and its rests turn together at (−1.75, 0.30, −0.06). The log points 38° north of east. Aim at `drum_strike`. The loose beater lies by the west rest and turns in the hand. |
| `basket_1` to `basket_4` | Carry, fill or tip | Centre of each woven base. The fourth rides on the head of the walker. |
| `broom` | Sweep a fan through the dust | Lower grip. Move the ends of the ribs along the ground. |
| `pot_1` to `pot_3` | Lift or roll | Base of each pot. |
| `hanging_gourd` | Push and let swing | Top of the cord at the eaves pole. |
| `path_palm_fruit`, `far_palm_fruit`, `west_palm_fruit` | Cut a bunch free | Centre of the bunch below each crown. |
| `windfall_01` to `windfall_12` | Pick up or roll | Centre of each fruit under the path palm. |
| `loose_branch_1` to `loose_branch_3` | Pick up or kick | Thick end of each fork. |
| `litter_root`, `litter_west`, `litter_open`, `litter_step` | Scatter or sweep | Each group turns about its own patch of earth. |

Leave the 86 mesh nodes in `look.json` under `movable_nodes` out of the static sky calculation. Their second UV samples a linear ramp in `occlusionTexture`. Red gives the share of light that gets past the object itself. Each mesh was traced alone, including the inside of the drum and pots. The ground keeps no trace of where a basket stood.

Use `step_top` at (−5.90, 0.30, 1.90) to enter. The `opening` camera is the boy's eye at (−5.34, 0.62, 0.13). His body anchor `lie_boy` is at (−5.23, 0.30, −0.14). The drum rests at 0.30 m and `drum_strike` is at 1.42 m. The wide view keeps the seated figures at the front. The game stays at the west end.

### Matching the Square's light

Use the noon sky and sun in `look.json`. A meter facing the sun reads 90,000 lux from the sun alone. On level ground the sky adds 28,000 lux. The open clay sets the exposure at EV 11.7. Both views start the haze at the eye with 1,190 m visibility. The fraction of light that reaches the eye from a surface at distance `d` metres is `exp(−3.912 × d / 1190)`. In the wide reference Cycles traces the sun and sky through air in the gaps between the trees. Other views estimate the colour of the air from the sky along the view ray.

### Matching the Landing's light

**Load `shared/look.json` for level 0 in the engine.** Build it with [`--shared`](../art/readme.md#the-landing). Its model references the textures beside it. The self-contained `landing_lod0.glb` includes the lossless 4K dry surface map and exceeds the engine's 128 MiB limit per file. Keep that copy for Blender checks.

Compare indirect light with the unlabelled `cycles_wide_honest.png`. The approved art reference lifts the clay colour returned to indirect diffuse rays by (3.12, 2.58, 1.97), clamped to one. The honest reference bypasses the lift. Both use the same camera, sky, sun and exposure. Keep the lighting correction out of the ground maps.

The [ground values](engine-steps.md#the-grounds-masks-and-layers) are in `ground.json` and each material's `extras.ground`. Interpolate specular strength from 0.034 dry to 0.65 wet with wetness squared. The glTF fallback uses the dry value. Thatch and leaves give up some of their reflected light to transmission. The export records the remaining fraction in `KHR_materials_specular`.

### What moves at the Landing

The four levels keep the same root names. Coordinates below are glTF metres (X, Y up, Z). **Scene** means the place origin (0, 0, 0), with placement in the mesh vertices. **Dad** means the origin of the separate `dad_with_paddle.glb`, placed at `dad_carve`. Grouped parts move together. No object cuts a hole in the ground and no cast shadow is baked into it.

Sizes are approximate level 0 dimensions in metres, rounded from the meshes. Baskets give diameter × height, hulls give length × beam and lines give the span of the tied assembly. Weight classes are estimates for handling the empty props. Light takes one hand, medium needs two, heavy can be rolled or dragged, and fixed is anchored or needs help to move. These are animation notes. The simulation decides which actions are available.

**`rpg check` reads this table.** A thing in `content/places/village.toml` names its node, and has to stand within half a metre of it on the map. The check finds the row by the names between backquotes, and the place by the last three numbers in brackets under Pivot, in glTF metres from the Landing's origin. When a rebuild moves something, change it here, and the check says which things have to follow. How each one looks after somebody has touched it is beside the thing, under `shows`. Heights are not compared.

| Root node | What a hand can do | Pivot | Size (m) | Weight | Rest and what stays behind |
| --- | --- | --- | --- | --- | --- |
| `basket_path` | Lift by the lip, tip over | Base (−2.620, 0.003, −5.060) | 0.45 × 0.36 | Light | Path beside the stool. Closed bottom over clay. |
| `basket_shelter` | Lift with both hands | Base (−3.100, 0.011, −6.990) | 0.56 × 0.65 | Medium | Under the shelter. Closed bottom over clay. |
| `basket_net` | Move aside to reach the net | Base (−2.870, −0.003, −9.270) | 0.51 × 0.70 | Medium | Beside the rear rack. Closed bottom over clay. |
| `basket_creek` | Pick up, tip out | Base (−0.780, −0.254, −9.700) | 0.37 × 0.58 | Light | Slope beside the creek. Closed bottom over mud. |
| `stool` | Lift by the seat, set down | Base (−2.130, −0.006, −4.300) | 0.36 × 0.34 × 0.34 | Medium | Front of shelter. Complete underside and feet over clay. |
| `loose_log` | Roll, brace or drag | Base (−2.189, 0.004, −4.806) | 0.85 × 0.34 | Heavy | In front of Dad. Both ends are closed. His stump stays put. |
| `trunk` | Brace a hand, roll when empty | Base (−1.640, 0.007, −5.660) | 0.45 × 0.45 | Heavy | Dad's stump. Closed base. Move `dad_carve` and the person separately. |
| `log` | Lean on, roll with help | Base (−4.750, −0.009, −16.900) | 2.55 × 0.45 | Heavy | Creek seat. Both cut ends travel with it. Move `seat_dad` and `seat_boy` separately. |
| `painter_long` | Pull, slacken or untie | Post wrap (4.300, −0.407, −7.040) | 0.82 span | Light | From stake to long bow. Both wraps travel with the line. Stake and hull remain. |
| `painter_efiong` | Pull, slacken or untie | Post wrap (−0.330, −0.407, −24.330) | 0.84 span | Light | At Efiong's shoal. Both complete stakes belong to `moorings`, one fixed group at Scene. |
| `Paddle` | Take by shaft, turn for carving | Base in Dad (−0.195, 0.442, 0.472). At `dad_carve` that is (−1.689, 0.449, −5.152) | 1.13 × 0.18 | Light | Across Dad's lap. The hands stay, so change the grip pose. |
| `Handle`, `Knife` | Grip handle, guide edge | Dad | 0.13 and 0.08 | Light | Two roots make one tool in Dad's hand. Move them together. |
| `Shaving`, `Shaving.001`, `Shaving.002` | Brush away individually | Dad | 0.02 each | Light | At the knife edge. Tool and paddle remain intact. |
| `spear_net` | Lift a skirt, pull off | Scene | 1.37 × 1.48 footprint | Medium | Draped over the shaft. Lifting reveals the complete spear. |
| `spear` | Grip the shaft, draw out | Scene. Grip at `under_net` (−1.910, 0.624, −8.650) | 1.50 long | Light | Two forks. Replace the taut net with a collapsed one if the spear goes first. |
| `rest` | Brace against either fork | Scene | 0.99 × 0.79 | Fixed | Both forks together in clay. The shaft and cloth are independent. |
| `rack_a_nets` | Gather, lift or untie | Scene. Middle (−3.180, 1.000, −4.700) | 1.36 × 1.79 | Medium | Front frame. Its ties belong to it. |
| `rack_b_nets` | Gather, lift or untie | Scene | 1.70 × 1.43 | Medium | Rear frame. Its ties belong to it. |
| `rack_a`, `rack_b` | Steady a crossbar | Scene | 1.82 × 2.03 and 2.16 × 1.68 | Fixed | Each rack is one frame in the bank. Remove its net too. |
| `canoe_long` | Grip rail, push off | Keel (3.850, −0.990, −12.250) | 9.40 × 1.23 | Heavy | Afloat by the near stake. Free the painter. |
| `canoe_efiong` | Pull to shore, push off | Keel (2.950, −0.984, −22.920) | 6.30 × 0.82 | Heavy | Afloat by the shoal. Free the painter. |
| `canoe_dad` | Guide by rail | Keel (−2.790, −0.850, −27.910) | 5.70 × 0.74 | Heavy | Afloat beyond the shoal. Carry the net separately. |
| `canoe_little` | Guide by rail | Keel (9.230, −0.941, −17.670) | 3.70 × 0.57 | Heavy | Afloat near the mangroves. |
| `canoe_mended` | Rock or turn with help | Keel (−6.000, 0.585, −5.000) | 5.20 × 0.79 | Heavy | Overturned ashore. The repair moves with the hull. |
| `canoe_dad_net` | Lift the bundle | Scene | 1.28 × 0.52 | Medium | Inside Dad's canoe. The dugout is complete underneath. |
| `trap_door` | Slide up along +Y | Sill (8.400, −0.820, −25.084) | 0.63 × 1.92 | Medium | Opens the trap entrance. The pen remains. |
| `trap` | Steady the pen | Scene | 4.85 × 4.91 footprint | Fixed | Pen and wings together in the creek bed. Hide the door too when removing. |
| `adze curls` | Sweep away as a group | Scene. Middle of the heap (−1.400, 0.000, −5.020) | 1.98 × 1.26 patch | Light | 108 chips at level 0 on the clay at Dad's feet. |
| `fallen leaves`, `crumbs` | Clear each group | Scene | 5.53 × 4.61 and 10.69 × 23.14 patches | Light | Surface litter over the path and bank. Individual pieces are merged. |
| `wrack`, `twigs` | Clear each group | Scene. Nearest the stones, the line is at (1.660, −0.800, −9.400) | Both span about 20 | Light | Tide line. Wet relief remains on the bed. |
| `lashings` | Hold a tie, hide all ties together | Scene | 4.11 × 3.63 spread | Fixed | One group of ropes around `shelter`. The poles and instanced thatch remain. |

Each canoe includes its seats and repairs. Move its `mooring_*` anchor, any tether still attached and the water cutout with the hull. The bank or creek bed beneath each hull is continuous.

### Trunks at the Landing

`look.json` lists every trunk within reach of the walk under `trunks`, measured from the finished model, so the game need not keep its own copy.

| Field | Meaning |
| --- | --- |
| `node` | The node of the trunk's wood in the model. |
| `at` | The foot of the trunk in glTF metres: the clay straight below the middle of the trunk at chest height, 1.3 m up. |
| `radius` | The trunk's radius at chest height. |
| `roots` | How far from `at` anything of the tree stands below one metre, stilt roots and roots that hang from the limbs included. |

A circle of radius `roots` about `at` holds the whole cage of a mangrove, so the boy cannot be caught in it. The bush mangoes and the palms have no cage, and their `roots` is the flare at the foot. The nine mangroves on the shoulder are red mangrove, *Rhizophora racemosa*, and the four fruit trees are bush mango, *Irvingia gabonensis*.

### What the camera may pass through

`look.json` names every material of the model under `materials`, with what it is to the game's camera. Under `nodes` it names the few nodes that are not what their material says. Both lists are kept in [handover.py](../art/blender/landing_real/handover.py). The build stops at a material that has no class, at an entry of `nodes` that names no node, and at one that changes nothing.

| Class | What it holds | What the camera does |
| --- | --- | --- |
| `ground` | The clay he walks on and the banks beyond it: every tile of `landing_ground`, and `inland clay`, `creek shelf` and `deep green`. | Stays above it. |
| `solid` | Trunks, limbs, roots, posts, walls, roofs and hulls. | Stops at it. |
| `brush` | Leaves, grass and the flat crowns far off. The young palms' modelled leaflets, `palm leaflets`, are leaves too. | Sees through it from a distance, and keeps its lens out of it. |
| `net` | The fishing nets: on the two racks, on the spear and stowed in the canoe. They wear `tied meshes`. | Sees through it from a distance, and keeps its lens out of its meshes. |
| `debris` | Litter, fruit, cords and tools. | Takes no notice of it. |

A material has one class. A node listed in `nodes` has the class written there, whatever it wears. Each node is listed by its own name, so the copies that Blender numbers (`eave fringe.001`) each have a line.

| Node | It wears | In `nodes` | Why |
| --- | --- | --- | --- |
| `eave fringe` and its 31 copies, `palm verge`, `palm undersides` | `dried palm`, solid with the thatch | `brush` | The loose ends of the thatch, which hang below the roof and give way. |
| `gable spray stems`, `rear spray stems` | `tidal bark` | `brush` | The stalks of the leaf sprays by the shelter, no thicker than a finger. |
| `overhanging forks` | `branch bark` | `brush` | The thin ends of the branch over the path. |
| `verge_basket_path` | `hewn wood` | `debris` | A basket at the side of the path. |

With the two lists the game needs no rule about a name. `basket_net` is the cane basket that stands by the net. It is `hewn wood` and solid, and no list says otherwise.

A tree's thin shoots are still solid. They are in its skin and wear its bark, and they cannot have a node of their own: the model stands at its limit of 1,272 placements.

## The creek's water

A tidal creek is slow and brown, and nearly all of what you see on it is sky. Look down and it is `#5C5A3C`, clear for about a hand's depth and then nothing. Look across and it is a mirror that is never quite still: long, low swells a metre or two apart and a centimetre high, sliding one way with the tide, and small cat's paws where the one wind touches it. It never has waves, foam or a sharp glitter. The tide shows at the edge and not in the middle: a dark wet band as wide as a stride where the water was a minute ago, a line of leaves and husks at the top of it, and water standing in every footprint below. Things tell you which way it runs: a leaf goes past, a moored canoe swings on its rope, a stake in the water trails a small V. At golden hour the sun lays one broken path from the far bank to your feet, and the mangroves' reflections are darker than the mangroves. Rain takes the mirror away: rings first, then a grey skin. One thing the engine must do: never draw water inside a hull. A canoe's floor sits lower than the creek, so the surface needs a mask in the shape of each hull at the waterline (`bail` in `places.py` cuts one for the pictures). The current Cycles reference cuts the water around each dugout in `landing_real/boats.py`. Its ripple field, the pools and trapped bubbles are stills. The engine supplies moving water.

## What is recorded

| What | Source |
| --- | --- |
| The board game: two rows of six, two stores, four seeds each, sown anticlockwise; four in the last pit is a capture; the winner owns a seventh pit next round. Written down among the Oron, on the Cross River estuary, in 1937 | H. J. R. Murray, *A History of Board-Games Other Than Chess* (1951), p. 186, from K. C. Murray. We read [Ludii's summary](https://ludii.games/data.php?gameId=208), not the book |
| A "very hard grey-green seed" as the counter; boards shaped underneath like rows of cups | K. P. Humpidge, "A Nigerian Game", *Nigeria* 16 (1938), [copy](https://healthy.uwaterloo.ca/museum/Archives/Mancala%20Articles/Nigeria/index.html) |
| The Shed's plan: a rectangular hall, high gabled roof, ridge on three posts in feet of polished clay, the front one carved, a low wall round the rest, clay couches against it | G. I. Jones, quoted by the [Cambridge museum](https://collections.maa.cam.ac.uk/photographs/306353) |
| The great slit drum, cut from one block | The same collection, and P. A. Talbot, [*Life in Southern Nigeria*](https://archive.org/details/lifeinsouthernni00talb) (1923) |
| Dugout canoes, "felled, halved and hollowed"; a trap with a door at the water's edge | Talbot, the same book |
| Canoes singed black, five to seven thwarts | A fishing-craft study, seen only as a search extract. [Ibani canoes](https://www.emkp.org/ibani-canoes-bonny-island/) for the shape |
| Woven fish traps among the Ibibio | [setting.md](research/setting.md) |

## What we left out on purpose

- Halls like this also belonged to closed societies that shut women out. We took the building and left the society, its back room and its rules. Here any adult may speak.
- Great drums often carried figures. Ours is plain.
- Talbot says the three bosses on some canoes' bows stand for a spirit. Ours have plain bows.
- Some boards have a carved head. Ours has none.

## What we made up

- The nine family marks, and what each means (`craft.py`). They are not writing, and not copied from nsibidi, uli or any other real system. A reader from the region should confirm that they look like nothing they should not.
- The Shed's rounded end, and its ridge that climbs like a drawn-up canoe. The sources describe a rectangle.
- Nine posts and nine hollows for nine families; the position on the board; the notches; the sea bean that replaced a lost seed.
- That the tide alone fills the trap. We know of the traps and the door, not of how each was worked.
- Everything Dad left lying about, the spear under the net, and the trunk he has just begun.
