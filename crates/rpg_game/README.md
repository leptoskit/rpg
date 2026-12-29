# `rpg-game`

The game, as far as it goes: you walk about at the Landing at golden hour, as the boy.

```sh
cd crates/rpg_game
mbx build --release
alias rpg-game="$PWD/../rpg_look/target/release/rpg-game"

rpg-game play                                  # quest2-parcel: the boy is beside Dad, and free to go
rpg-game play --scenario quest2-listen         # any scenario, or a saved game
rpg-game play --player curious --seconds 40    # watch the automatic player, and time the frames
rpg-game film --out out/engine_landing.mp4     # a minute of it, without a window
```

It needs the models in `out/art`, which are not in the repository. `--art` says where else they are. `film` needs `ffmpeg`.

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
| Quit | Esc | Menu |

All of it is one table in `src/hands.rs`. Another way to play is more rows there. The controller has not been tried yet.

## How it is put together

- **`rpg_core` is the truth.** It ticks sixty times a second, in the engine's fixed steps, and the engine draws everyone between the last two ticks. The camera and the models read the state and never write to it. A test plays a whole scenario through the game, at a frame rate that is not the rules', and wants the same hash as without a picture. `film` checks the same after every film.
- **The place comes from `rpg_look`**, which is the one reader of `look.json`. So the light, the sky and the exposure are the bench's.
- **Only the height of the ground comes from the model.** Where the model ends, he goes on at the height he had. `[model.landing]` in `content/places/village.toml` says how the map and the model line up.
- **The camera** is over his right shoulder, at the height of his ear. It comes a little behind him as he sets off, and goes back round behind him as he walks. When Dad talks with him it turns part of the way, steps back and widens until Dad's head is in the picture. It comes closer when a post, the roof, the ground or somebody is in its way, or between it and him. Leaves and nets don't stop it.
- **Each person's file and clips are one entry** in `src/people.rs`, so a new export is a line.
- **Only what moved is written to.** The engine draws again whatever is written to, even with the same.

## What is missing

The boy and Dad are early models. The boy walks when he should run. Dad walks and carves. Nobody else is drawn, and what they say is marked *not drawn*. Tab lists them, with everything in the picture that is not right yet.

What he touches changes in the rules, and the panel says how. The picture doesn't change yet, because the engine can't move part of a model in a game. The creek is dry for the same kind of reason: there is no water in a game's world yet.

Until there is, the haze is much thicker than the target's. It hides where the ground ends, 15 to 20 m away. In the window all words are one small size, because that is all the engine has there. The film has the sizes that are meant.
