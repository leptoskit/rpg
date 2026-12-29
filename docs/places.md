# The Meeting Shed and the Landing

The sets for the first two quests, next to the family home. `art/blender/shed.py`, `board.py`, `landing.py` and `craft.py` build them and explain each choice where it is made. This page holds what the rest of the game needs: the names to look for, what is true, what we made up, and how the creek should behave.

## Names in the models

Every place is an empty node. Its x axis points where the person or thing faces.

| Model | Nodes |
| --- | --- |
| `shed_lod*.glb` | `board` (stand `board.glb` here), `seat_etebom`, `seat_nkoyo`, `lie_boy`, `drum_strike`, `step_top` |
| `board.glb` | `pit_01` to `pit_12`, anticlockwise from Etebom's left, the end nearest the boy; `store_etebom`, `store_nkoyo`; 48 loose seeds, `seed_01` to `seed_48`, of which the twelfth is called `the_seed` and leaves the board |
| `landing_lod*.glb` | `dad_kneel`, `seat_dad`, `seat_boy`, `path_home`, `under_net`, `mooring_efiong`, `mooring_dad`, `mooring_long`, `mooring_mended`, `mooring_little`; the mesh `trap_door` slides up from its own origin |

`landing_ground` has a second vertex colour, `wet` (`COLOR_1` in glTF), for the engine's ground blend: red is how wet the ground is, green how much of it is mud and not clay, blue how far feet and keels have worked it.

## The creek's water

A tidal creek is slow and brown, and nearly all of what you see on it is sky. Look down and it is `#5C5A3C`, clear for about a hand's depth and then nothing. Look across and it is a mirror that is never quite still: long, low swells a metre or two apart and a centimetre high, sliding one way with the tide, and small cat's paws where the one wind touches it. It never has waves, foam or a sharp glitter. The tide shows at the edge and not in the middle: a dark wet band as wide as a stride where the water was a minute ago, a line of leaves and husks at the top of it, and water standing in every footprint below. Things tell you which way it runs: a leaf goes past, a moored canoe swings on its rope, a stake in the water trails a small V. At golden hour the sun lays one broken path from the far bank to your feet, and the mangroves' reflections are darker than the mangroves. Rain takes the mirror away: rings first, then a grey skin. One thing the engine must do: never draw water inside a hull. A canoe's floor sits lower than the creek, so the surface needs a mask in the shape of each hull at the waterline (`bail` in `places.py` cuts one for the pictures). The pictures here use a flat plane and a planar reflection. They show the colour and the mirror, and nothing of the movement.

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
