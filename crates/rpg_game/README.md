# `rpg-game`

The game, as far as it goes: you walk about at the Landing at golden hour, as the boy.

```sh
cd crates/rpg_game
mbx build --release
alias rpg-game="$PWD/../rpg_look/target/release/rpg-game"

rpg-game play                                  # quest2-parcel: the boy is beside Dad, and free to go
rpg-game play --scenario quest2-listen         # any scenario, or a saved game
rpg-game play --player curious --seconds 40    # watch the automatic player, and time the frames
rpg-game play --replay out/walk.json           # what `rpg record` or somebody else did, once more
rpg-game film --out out/engine_landing.mp4     # a minute of it, without a window
```

It needs the models in `out/art`, which are not in the repository. `--art` says where else they are. The people are drawn with their textures packed by [`gpu_textures.py`](../../art/gpu_textures.py): `boy-real/fitted01/boy_L0.glb` into `out/game/boy-fitted01`, `dad-ready/dad_L0.glb` into `out/game/dad-ready`, and `dad-fit/dad_seated_L0.glb` into `out/game/dad-fit`. Their clips are read from `out/art` as they are.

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
| How far the mouse turns the camera | - and = | |
| Quit | Esc | Menu |

Click in the window and the mouse is his eyes. The first Esc gives it back, and so does going to another window. `--turns 1.5` starts with the camera turning half as far again.

All of it is one table in `src/hands.rs`. Another way to play is more rows there. The controller has not been tried yet.

## How it is put together

- **`rpg_core` is the truth.** It ticks sixty times a second, in the engine's fixed steps, and the engine draws everyone between the last two ticks. The camera and the models read the state and never write to it. A test plays a whole scenario through the game, at a frame rate that is not the rules', and wants the same hash as without a picture. `film` checks the same after every film.
- **The place comes from `rpg_look`**, which is the one reader of `look.json`. So the light, the sky and the exposure are the bench's.
- **Only the height of the ground comes from the model.** Where the model ends, he goes on at the height he had. `[model.landing]` in `content/places/village.toml` says how the map and the model line up.
- **The camera** is over his right shoulder, at the height of his ear. It comes a little behind him as he sets off, and goes back round behind him as he walks. When Dad talks with him it turns part of the way, steps back and widens until Dad's head is in the picture. It goes to his other shoulder when there is something at this one, turns or comes closer when a post, the roof, the ground or somebody is in its way, and doesn't look at him through a net or past somebody's back. Something as narrow as a post can still go by between them for a moment, and doesn't bring it closer. When he bends for something it looks down, and goes round to where that can be seen. Leaves don't stop it.
- **People look at things, and the rules say at what.** `src/gaze.rs` reads it from the view, so a recording looks the same way again. Whoever talks and whoever is talked to look at each other. Dad watches his hands as he carves, and glances up when the boy comes within three metres. The boy looks at what he can reach, and otherwise at somebody's work close by.
- **The words by a thing keep to it.** The mark is on the thing or there is none: when it is behind him or out of the picture, the words are at his side.
- **His body gets there after the rules do.** They have him on the stool, or with a mango in his hand, in one tick. `src/boy.rs` has him step up to it, turn round and sit down, or bend and close his hand. When the player wants him elsewhere he goes at once, and catches up as he walks. What he carries is in front of him while he walks, because that arm has a clip of its own over the others. There is no clip for setting off or stopping: both take longer than the rules do, and his feet would slide.
- **What he gives goes from hand to hand.** The rules pass it on in one tick. `src/handover.rs` has him step up to where the two clips fit together, start both in the same step, and draws the thing in the other hand from the moment they share. Uyai and the goat aren't drawn, so for them he holds it out and it is gone.
- **Small things have a model of their own**, `prop` in `content/places/village.toml`, and `src/things.rs` draws the way from his hand to where the rules say they end up. `high`, `grip` and `above` there say how it lies in his hand.
- **Parts of the place move** for the things in `MOVES`, also in `src/things.rs`. So far that is the net over the spear. The rest of the list is a name each, once somebody has looked at it.
- **Each person's file and clips are one entry** in `src/people.rs`, so a new export is a line. The clips are in a file of their own, for all levels of detail.
- **It is dark until the picture is whole.** In the window everyone is put in their place first. Then the rules wait behind a cover until the engine has all it needs to draw what the camera sees.
- **It is darker where things are close together**, under a foot or a basket. `--no-contact-shadows` shows what that does.
- **Shade isn't lifted yet.** The scene asks for local exposure, and `LIFT` in `src/play.rs` turns it off: the engine lets the whole sky in under a roof, so the shade there is too bright already.
- **Only what moved is written to.** The engine draws again whatever is written to, even with the same.

## What is missing

Dad has two models: one on his feet, and one that sits and carves. He goes from one to the other in a single frame, without sitting down. Both he and the boy are drawn from their finest model at every distance, because a character can't change to another level while it moves. With the sun behind them, single curls light up as specks. Nobody else is drawn, and what they say is marked *not drawn*. Tab lists them, with everything in the picture that is not right yet.

Most of what he touches changes in the rules, and the panel says how. No mark is left on the ground yet, and nothing gets wet. What feet and the camera run into stays where the model has it.

The haze is the scene's own. The way home follows the drawn track to its last house. About 21 m inland a row of bushes stands across the track, and he goes through them. The two houses at the end were made to be seen from the Landing, and are about a third of their size. Mum's painted wall isn't drawn there. In the window all words are one small size, because that is all the engine has there. The film has the sizes that are meant.
