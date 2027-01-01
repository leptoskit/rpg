# `rpg-game`

Walk with the boy to Home from the Landing or the Meeting Shed.

```sh
cd crates/rpg_game
mbx build --release
alias rpg-game="$PWD/../rpg_look/target/release/rpg-game"

rpg-game play                                  # quest2-parcel: the boy is beside Dad, and free to go
rpg-game play --scenario quest1-start          # at the board in the Meeting Shed
rpg-game play --scenario quest2-listen         # any scenario, or a saved game
rpg-game play --player curious --seconds 40    # watch the automatic player, and time the frames
rpg-game play --replay out/walk.json           # what `rpg record` or somebody else did, once more
rpg-game play --at Q2-310                      # jump straight to a line, paused with a 3 s lead-in
rpg-game play --moment out/moments/m.json      # open a saved moment (or `/m1/...` short string), paused
rpg-game shot --at Q2-310 --out out/engine_q2-310.png  # render one still of a moment without a window
rpg-game film --out out/engine_landing.mp4     # a minute of it, without a window
```

Supply the following folders under `out/art`, or use `--art` to point to another art root. The game reads the shipping files directly.

| What | Folder |
| --- | --- |
| Landing | `landing-real/terms-14/shared` |
| Boy | `people-skin/boy` |
| Dad, knife and paddle | `people-skin/dad` |
| Mum | `people-skin/mum` |
| Uyai | `uyai-real/sunny03/final/scatter` |
| Home | `home-real/home-03/shared` |
| Square and Meeting Shed | `square-real/clay-root/shared` |
| Goat | `goat-real/shipping-3` |
| Hens | `hens-real/hens-01` |
| Ghost crabs | `crab/crab-01` |
| Quest objects | `quest-things/quest-01/desktop` |
| Shore objects | `quest-things/shore-01/desktop` |
| Shared motion clips | `../motion/ready/{child_8,adult_5,mum_2}.glb` |

`LANDING` in `src/main.rs` selects the place. `HOME` in `src/home.rs` selects the house and all five finishes on its wall. The three maps for each wall state come from `placement.json`. Only the patch changes when the boy touches the wall. The seven distant previews are hidden and have no colliders. The yard, verge and step share the Landing's footing and camera queries.

The west door opens onto the room. Stand inside and turn the camera to look at the pots, basket, stool, mat, pegs and wrapper. The panel names what he sees. The village map keeps him outside the three runs of fence. The back path is closed at the thicket between the fence and the shade tree for now. With the controls in hand he also stops one footfall short of the edge of the modelled ground.

`film` needs `ffmpeg`. `--from 14 --seconds 5` films only a part, and `--beside 1.8,0.4,0` has the camera beside him instead of behind: so far to his right, up from his feet and ahead of him.

## Playing

| | Keyboard and mouse | Xbox controller |
| --- | --- | --- |
| Walk, and look | WASD, and the mouse | The sticks |
| Run | Shift | RT |
| Do what the words by a thing say. Hold it if they say so | E, or click | A |
| Another thing to do to it, or another line of a list | Up and down, or 1 to 6 | D-pad |
| Put down what he carries | Q | B |
| Hurry past a line | Space | Y |
| What is going on underneath | Tab | View |
| Leave him and fly. Again to go back | C, with R and F for up and down | Right stick, with RB and LB |
| Pause or resume the rules while keeping the camera live | P | |
| Advance one tick while paused | . | |
| Save the current instant as a moment in `out/moments/` | M | |
| How far the mouse turns the camera | - and = | |
| Quit | Esc | Menu |

Click in the window and the mouse is his eyes. The first Esc gives it back, and so does going to another window. `--turns 1.5` starts with the camera turning half as far again.

All of it is one table in `src/hands.rs`. Another way to play is more rows there. The controller has not been tried yet.

## How it is put together

- **`rpg_core` is the truth.** It ticks sixty times a second, in the engine's fixed steps, and the engine draws everyone between the last two ticks. The camera and the models read the state and never write to it. A test plays a whole scenario through the game, at a frame rate that is not the rules', and wants the same hash as without a picture. `film` checks the same after every film.
- **The village uses the Landing's light, sky and exposure** from `rpg_look`. Home and the Square share the pack loader in `src/place.rs`.
- **The Square's loose objects** come from `movable_nodes` in its `look.json`. Each has a named entity, a transform and a mesh collider. Repeated shapes share their model. The loader follows the board and pit transforms to place each seed. Loose objects stay at level zero and leave the picture with the Square. The built-in clay bench is part of `clay_hall`. The game lays `broom` on the clay and hides `hanging_gourd` with its collision off until the art gives it a support.
- **Only the height of the ground comes from the model.** Where the model ends, he goes on at the height he had. `[model.landing]` and `[model.square]` in `content/places/village.toml` set the origins and bearings. Home uses its pack's `placement.json`. The Square’s textured outer yard meets Home’s east verge at village easting 84. `src/seam.rs` fits those edges in memory, keeps the old bank below the swept clay and clears the route through the western tree line.
- **The camera** is over his right shoulder, at the height of his ear. It comes a little behind him as he sets off, and goes back round behind him as he walks. Solid colliders come from each pack's `look.json` `"materials"` and `"nodes"` maps (using the five classes `ground`, `solid`, `brush`, `net`, `debris`; falling back to built-in rules for older packs such as `terms-13` that omit `nodes`, with a test failing on any unclassified material), covering trunks, posts, walls, fences, `basket_net` and the hollow silk-cotton root with swept-sphere checks so rails and buttresses cannot clip the lens. Fence rails, rack bars and dense lower-third grass are kept clear of the lens and the boy's forehead by lifting or steering the camera rather than dithering in the shader. Thin shelter posts within 1 m and hung nets within 1.5 m that cover more than a fifth of the frame slide the camera sideways or pull it in so cords and posts never block the view. Real camera cuts (preset jumps, free-camera toggle, film seek, and large teleports) insert `CameraCut` so temporal AA and adaptation reset cleanly. When a conversation or handover begins within talking distance, `choose_exchange` picks one shoulder, angle and distance that keeps both faces and the hands clear of posts, scores against large foreground posts near the edges of the frame, prefers at least a three-quarter view of the boy, and holds steady without drifting; while walking toward a speaking parent up to 11 m away, `way_round` steers posts clear of their face. When he bends for something it looks down, and goes round to where that can be seen.
- **People look at things, and the rules say at what.** `src/gaze.rs` reads it from the view, so a recording looks the same way again. Whoever talks and whoever is talked to look at each other. Explicit `pose` and `carries` fields on orders (checked by `rpg check`) drive character actions and held props instead of searching English prose. Dad sits down on the log and carves on the same rig he walks with. When the boy comes within three metres Dad waits for the knife to pause, then looks up and smiles once that visit. The hands keep their keyed motion. Mum walks with `walk_wrapped`. When her order puts her at the wall she steps within reach and follows the brush with her hand and eyes. There is no painting clip or order to sit. Uyai (`src/uyai.rs`) sits back against Mum's wall facing away from it, leans, holds up her hand, points (lowering her arm after ~3 s to listen and look at whoever is speaking, and raising it again when she next speaks), takes and eats fruit, walks at 1.1 m/s and runs at 2.6 m/s (entering `run` at `walk`'s cycle boundary with her pelvis grounded), and pinches the edge of her brother's wrapper while he holds `Stand` 408 mm to her right and looks down at her with a blink. The boy looks at what he can reach, and otherwise at somebody's work close by.
- **The words by a thing keep to it.** The mark is on the thing or there is none: when it is behind him or out of the picture, the words are at his side.
- **His body gets there after the rules do.** They have him on the stool, or with a mango in his hand, in one tick. `src/boy.rs` has him step up to it, turn round and sit down, or bend and close his hand. When the player wants him elsewhere he goes at once, and catches up as he walks. What he carries is in front of him while he walks, because that arm has a clip of its own over the others. There is no clip for setting off or stopping: both take longer than the rules do, and his feet would slide.
- **What he gives goes from hand to hand.** The rules pass it on in one tick. `src/handover.rs` has him step up to where the two clips fit together, start both in the same step, and draws the thing in the other hand from the moment they share. For Uyai and the goat he holds the gift out and it disappears.
- **Small things have a model of their own**, `prop` in `content/places/village.toml`, and `src/things.rs` draws the way from his hand to where the rules say they end up. `high`, `grip` and `above` there say how it lies in his hand.
- **Parts of the place move.** `src/things.rs` lifts the net over the spear. `src/furniture.rs` moves the stool and the two loose baskets on the Landing. Their finest meshes stay in the picture, and the low points of each mesh find the clay. The rules give the middle of a fallen thing and the direction from its feet to its top. That turn replaces the old fixed turn for the crab basket.
- **The boy steps up and bends** for a shove or a lift. The picture waits for his right palm to reach a point on the mesh. Walking away interrupts the reach. Running into something starts the fall immediately. A save in mid-fall gives the starting point and both ticks, so the picture can resume without a new push. A save does not keep the extra time he spent reaching or the bounce afterwards.
- **Place geometry switches levels of detail by screen size**, driven by `[detail]` in `content/places/village.toml` (`src/lod.rs`). Unchanged and pinned nodes are pruned before upload, and `Parts3d` visibility flips only when a node crosses its threshold with hysteresis.
- **People change detail with their size in the picture.** Each pack supplies `_L0.glb` through `_L3.glb`. On the Landing's wide lens, Dad steps down at about 4.5, 8.5 and 20 m, Mum at 4.5, 7.5 and 20 m, Uyai at 3.5, 6 and 20 m, and the boy at 4, 6 and 20 m. This keeps the parents' faces detailed during a conversation and the boy's shoulder knot intact when the camera pulls back for a sprint. A narrower field of view keeps detail farther out. The engine returns to a finer mesh when the person fills 10% more of the frame than at the outward switch. `Body::with_level` keeps one skeleton and one animation running through every change, including gaze, lips and hand attachments.
- **The five quest objects** (`src/quest.rs`) load from `quest-things/quest-01/desktop` using `quest_things.json`: the parcel and smoked fish (handover, unfolding, whole vs. broken fish, and the missed last piece), the shy-leaf patch and carried/planted clod (`Shy` clip), the hollow silk-cotton root (mossy vs. toe-scraped), and the fallen leaf boat / goat's bitten half leaf (locked to the doe's animated `leaf` jaw joint).
- **The shore objects** (`src/shore.rs`) load from `quest-things/shore-01/desktop` using `shore_things.json`: stepping stones (darkening when wet/soaked and easing back to dry), silk-cotton pods (rolling about X when kicked, splitting into `split_pod` and `white_fluff`), Mum's burnt stick (raising its `Worn` morph key as `low_wall` is marked), and the tide twig with Uyai's planted leaf on the creek bank. Each switches between `lod0`, `lod1` and `lod2` by the `[[detail.exception]]` screen-size rules in `content/places/village.toml`.
- **The two hens** (`src/hens.rs`) load from `hens-real/hens-01` (`brown_hen.bc7.glb`, `grey_hen.bc7.glb`, `perches.json`). They look, peck and walk around Home's yard at distinct speeds (0.96 and 1.05) and phases. When shooed they run, lift over the eastern eave along `steps.py`'s `flap_up` approach onto their `perches.json` offsets at `roof_edge`, and loop `settle` facing north.
- **The ghost crabs** (`src/crabs.rs`) load from `crab/crab-01` (`crab.json`, verified against `locked.sha256`). Eight deterministic colonies live along the Landing's dry tidal mud with plane-fitted burrows (four burrow variants sharing deduplicated textures). Each crab wanders near its own burrow at 0.12 m/s, raises claws (`claws_up` → `threat`) when the boy walks within 1.5 m, runs home at 0.72 m/s and dives from 7.5 cm out when he runs or comes within 0.8 m, stays underground until he has been at least 3 m away, and peeks over the rim (`emerge` watch loop, keys 22–66) before emerging. Crabs and burrows switch to their far level from 4 m (`size = 0.22`, `max_level = 1`).
- **Each person's file and clips are one entry** in `src/people.rs`, so a new export is a line. Boy, Dad and Mum read SHA-256-verified clips from `../motion/ready/{child_8,adult_5,mum_2}.glb` (Dad keeps `carve` from `people-skin/dad/dad_clips.glb`). When lifting a shy leaf the boy plays `kneel_down` → `kneel_scoop` (clod appears at `passes = 2.45 s`) → `kneel_up` and carries the clod centered between both cupped palms with `carry_cupped`. Carrying clips that expose skin through a wrapper in engine stills (Dad's `lift`/`set_down`, Mum's `lift`/`set_down`/`walk_head`) stay excluded until the cloth is fixed.
- **It is dark until the picture is whole.** In the window everyone is put in their place first. Then the rules wait behind a cover until the engine has all it needs to draw what the camera sees.
- **It is darker where things are close together**, under a foot or a basket. `--no-contact-shadows` shows what that does.
- **Baked light probes, adaptive exposure, and local shade lift stay off by default** (`LIFT = None`, `adaptation = None`). Passing `--probes [FILE]` (or setting `RPG_PROBES=1` / `RPG_PROBES=<path>`) SHA-256-verifies the v2 `.probes` bake against its `SHA256SUMS*.txt` manifest, attaches `LightProbes3d`, and enables `Adaptation::natural()` (with `point` tracking the boy's head) together with the place's `look.json` local-exposure curve via `rpg_look::Place::local_exposure` (falling back to `LocalExposure::natural()`) so people in deep roof shade stay legible without turning into silhouettes.
- **Shade isn't lifted without probes.** Without `--probes`, `LIFT` in `src/play.rs` stays `None`: the engine lets the whole sky in under a roof, so the shade there is already bright. `--probes` remains off by default until interior bakes and probe-lit haze land.
- **Only what moved is written to.** The engine draws again whatever is written to, even with the same.

The doe follows village orders on the ground and on the ridge. The roof uses the [fitted stance](../../docs/animals.md#playback) at `roof_edge`. The two heard bleats cue the jaw motion. She braces when Dad gets under the roof. The four BC7 meshes share clip names and switch at 2, 6 and 20 m with the same clip phase. The engine plays these clips directly, without the human foot solver.

## What is missing

The spring is still missing. The doe’s climb behind Home is a stand-in. Her clip covers a 30 cm ledge and the route rises 5.8 m. She waits on the ground until both ends of the move are outside the same edge of the picture. The bleat has no audio here. Ground marks and wetness outside the patch on the wall and the stepping stones are missing. The boy can go through some of the bushes. Backlit hair can sparkle. The window uses a single text size. The film has the intended sizes.
