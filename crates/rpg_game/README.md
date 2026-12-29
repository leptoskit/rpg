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

It needs the models in `out/art`, which are not in the repository. `--art` says where else they are. The boy is `boy-real/stride02/boy_L0.glb` with his textures packed by [`gpu_textures.py`](../../art/gpu_textures.py), in `out/game/boy-stride02`. `film` needs `ffmpeg`, and `--from 14 --seconds 5` films only a part.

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
- **His body gets there after the rules do.** They have him on the stool, or with a mango in his hand, in one tick. `src/boy.rs` has him step up to it, turn round and sit down, or bend and close his hand. When the player wants him elsewhere he goes at once, and catches up as he walks. There is no clip for setting off or stopping: both take longer than the rules do, and his feet would slide.
- **Small things have a model of their own**, `prop` in `content/places/village.toml`, and `src/things.rs` draws the way from his hand to where the rules say they end up. `high`, `grip` and `above` there say how it lies in his hand.
- **Parts of the place move** for the things in `MOVES`, also in `src/things.rs`. So far that is the net over the spear. The rest of the list is a name each, once somebody has looked at it.
- **Each person's file and clips are one entry** in `src/people.rs`, so a new export is a line. Clips can come from another file: the boy's are in `boy-real/boy_clips.glb`, for all his levels of detail.
- **Only what moved is written to.** The engine draws again whatever is written to, even with the same.

## What is missing

Dad is an early model, who walks and carves. The boy is drawn from his finest model at every distance, because a character can't change to another level while it moves. From about 4 m the skin between his curls then shows as light specks. The coarser levels have few or none. Nobody else is drawn, and what they say is marked *not drawn*. Tab lists them, with everything in the picture that is not right yet.

Most of what he touches changes in the rules, and the panel says how. No mark is left on the ground yet, and nothing gets wet. What feet and the camera run into stays where the model has it.

The haze is the scene's own. The way home is drawn as a picture, and the rules don't know it yet: their path leaves the drawn track about 5 m inland and goes over the bank beside it, through the trees. In the window all words are one small size, because that is all the engine has there. The film has the sizes that are meant.
