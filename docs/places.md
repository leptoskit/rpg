# The Meeting Shed and the Landing

The sets for the first two quests, next to the family home. `art/blender/shed.py`, `board.py`, `landing.py`, `craft.py` and [the current Landing](../art/blender/landing_real/layout.py) build them and explain each choice where it is made. This page holds what the rest of the game needs: the names to look for, what is true, what we made up, and how the creek should behave.

**The original models give the plan.** The game is [photoreal](art-direction.md), so every shape and surface here will be rebuilt: scanned earth, mud, wood and thatch first, then handwork on top. A rebuild starts from its [target picture](look-targets.md) and passes [both gates](art-direction.md#draw-the-target-then-match-it), Cycles and then our engine. The layout, sizes, story props, names and sources stay. The next section says what a rebuild must keep.

## What a rebuild must keep

The map uses metres east, north and up. The Shed is at (100, 124) and the Landing at (32, 92). The rebuilt Landing has its own local axes below.

**The Shed**

- It is 12.6 by 7.8 over the roof and its step, and 8.35 to the tip of the ridge. The hall is 5.0 wide between the low walls. Eaves poles are at 2.9.
- The west end is open from step to ridge and leans out. The ridge climbs toward it. The east end is round. This outline has to read in solid black from across the Square.
- Nine posts: eight round the hall, each with one family's mark, and the tall one at (-4.05, 0.16) with all nine, in order. The boy's family's post is the one beside the game. Nine worn hollows in the bench.
- The board is at (-5.25, -0.78), 0.69 by 0.19 by 0.07, on the 10 cm step. Its pits are 7.8 cm apart, and its seeds stand at the position `POSITION` in `board.py`, reached by legal play.
- From where the boy lies, (-5.34, -0.13) at 0.42 up, the whole board, both stools and the great tree 24 m south are in one frame. Nothing may stand between them.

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

### What moves at the Landing

All four levels use these names. Each name denotes one independently movable root unless the row says it is a group. Coordinates are glTF metres (X, Y up, Z), rounded to millimetres. Objects at the scene origin (0, 0, 0) have their placement in their vertices. Rotate those around the named anchor or a point on the mesh. Hiding a prop never removes a triangle of ground. None of the cast shadows are baked into the ground.

| What the player touches | Node and origin | What lifting it exposes |
| --- | --- | --- |
| Short basket on the path | `basket_path` (−2.620, 0.003, −5.060) | Closed base and intact clay |
| Tall basket under cover | `basket_shelter` (−3.100, 0.011, −6.990) | Closed base and intact clay |
| Basket by the net | `basket_net` (−2.870, −0.003, −9.270) | Closed base and intact clay |
| Basket by the creek | `basket_creek` (−0.780, −0.254, −9.700) | Closed base and intact bank |
| Three-legged stool | `stool` (−2.130, −0.006, −4.300) | Closed seat and feet, intact clay |
| Loose cut log | `loose_log` (−1.889, 0.005, −4.806) | Both ends and the underside are present. The stump stays put. |
| Dad's stump | `trunk` (−1.640, 0.007, −5.660) | Closed base and intact clay. Move the person and `dad_carve` separately. |
| Long seat by the creek | `log` (−4.750, −0.009, −16.900) | The splinters travel with it. The ground stays intact. Move `seat_dad` and `seat_boy` with the seat. |
| Long canoe's painter | `painter_long` (4.300, −0.407, −7.040) | Pivot at the post wrap. The complete stake and hull remain. |
| Efiong's painter | `painter_efiong` (−0.330, −0.407, −24.330) | Pivot at the post wrap. Both posts belong to one group, `moorings`, at the scene origin. |
| Paddle in Dad's hands | `Paddle` in the separate `dad_with_paddle.glb`, (−0.195, 0.442, 0.472) in Dad's frame | Pivot below the centre of the blade and handle together. Hands, knife and shavings stay in place. Change the grip pose when taking it. |
| Spear and its net | `spear`, `spear_net` and the two forked supports together as `rest`, each at the scene origin. `under_net` marks the shaft centre (−1.910, 0.624, −8.650). | Lifting the cloth reveals the entire spear. Taking the spear first needs a collapsed net to replace the straight ridge. |
| Drying nets | `rack_a_nets`, `rack_b_nets` at the scene origin | Each net includes its ties. `rack_a` and `rack_b` are independent frames at the same origin. |
| Five dugouts | `canoe_long` (3.850, −0.990, −12.250), `canoe_efiong` (2.950, −0.984, −22.920), `canoe_dad` (−2.790, −0.850, −27.910), `canoe_little` (9.230, −0.941, −17.670), `canoe_mended` (−6.000, 0.585, −5.000), each at mid-keel | Whole bed or bank below. Seats and repairs travel with the hull. Update the water cutout, corresponding `mooring_*` anchor and any attached line. |
| Net aboard Dad's canoe | `canoe_dad_net` at the scene origin | Complete dugout underneath. Move the bundle separately with the boat. |
| Fish trap | `trap_door` (8.400, −0.820, −25.084) and `trap` at the scene origin | Slide the door up along +Y to open the entrance. The pen and wings move as one. Removing both leaves the bed intact. |
| Shavings and litter | `adze curls` groups 108 chips at level 0. `wrack`, `twigs`, `fallen leaves` and `crumbs` each form a group at the scene origin. | Whole ground below. Dad's separate file also has three individual `Shaving` nodes (including `.001` and `.002`) in his frame. |
| Shelter ropes | `lashings` at the scene origin | One set of ties. The poles in `shelter` remain, with separate instances of the thatch bundles. |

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
