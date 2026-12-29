# `rpg-look`

Draws a scene through the game's own renderer, and puts it beside the target and the Cycles picture. Same camera, same sun, every time. Use it to show what an engine change does.

```sh
cd crates/rpg_look
mbx build --release
alias rpg-look="$PWD/target/release/rpg-look"

rpg-look shot landing --camera wide --size 1920x1080 --out out/engine_wide.png
rpg-look sheet landing --round 03 --before out/art/landing-real/engine_02_wide.png
rpg-look time landing --size 2560x1440 --without shadows
rpg-look open landing
```

`shot` writes the same bytes every time. Add `--plain` to leave the label off when you compare pixels.

`sheet` writes `engine_03_wide.png` and `engine_03_wide_sheet.png` for each camera, into the scene's folder or `--out`. An older picture is taken to be from the `wide` camera unless you say `--before waterline=engine_02_waterline.png`. Under the pictures are the export that was drawn, how the light was converted, and what is missing.

A picture's name starts with `target_`, `cycles_` or `engine_`, for what made it. Other names are refused.

`open` flies around the scene in a window. The keys are on the screen. `V` prints where you are as a camera you can paste into `look.json`.

## Time

`time` draws off screen for 36 seconds and gives the GPU's time for the frame and for each pass, in the export as it is now. It always times 1707×960 and 1280×720 as well as the sizes you ask for. `--without shadows` or `--without post` takes turns with and without that, and gives the difference.

Other programs share the GPU, and it changes speed to save power. So a fixed piece of work, the ruler, runs after every frame. The tool finds the speed the GPU ran at most, and drops each frame whose ruler was more than 5% off it on either side. Then it says whether to trust the result.

- Two runs compare only if their rulers agree. To compare two engines, run each a few times, in turns.
- The scene has to be the same too, and exports change often. Copy `look.json` and its model to a folder of their own, and time that.
- A pass counts from its first vertex to its last pixel, waits included. For what a thing really costs, use `--without`.
- One dim lamp stands in the scene, because the engine skips its lamp pass when there is none.
- The engine reports the camera's triangles, and not the shadow passes'.

## Use your own engine

Run this in `crates/rpg_look`, with `ENGINE` set to the full path of your LeptosKit checkout. No file needs editing:

```sh
engine='patch."https://github.com/leptoskit/leptoskit"'
mbx build --release \
  --config "$engine.leptoskit_game.path='$ENGINE/crates/leptoskit_game'" \
  --config "$engine.leptoskit_native.path='$ENGINE/crates/leptoskit_native'"
```

Cargo notes the change in `Cargo.lock`. Do not commit that: `git checkout Cargo.lock` puts it back.

For a before and after, build both and keep a copy of the first `rpg-look`.

## Scenes

A scene is a folder with a `look.json`. `landing` means `landing-real` in the nearest `out/art`, here or above. Name another place with `--art <folder>`, or give the scene's own folder instead of its name. `out/` is not committed, so in a worktree point `--art` at the checkout that has it.

A new scene or camera is a new file or entry, and no code. `look.json` holds the model, the cameras, the sun, the sky, the exposure, the tone curve and the water. Paths start at its folder, directions are glTF's, and `fov_degrees` is from top to bottom. A missing or impossible value is named, and nothing is drawn.

A camera's `target_image` and `cycles_image` can be left out, and the sheet then has no such panel.

To stand other models in the scene, list them. `at` is a node of the scene's model, and `offset` is metres from it along the scene's axes. `turn_degrees` turns the figure about the vertical, counter-clockwise from above:

```json
"figures": [
  { "model": "../dad-real/dad_seated_L0.glb", "at": "dad_carve", "turn_degrees": 90, "offset": [0, -0.41, 0],
    "hold": { "clip": "Carve", "seconds": 0.8 } }
]
```

A model can hold its textures and geometry, or name files beside it, in PNG, JPEG or KTX2. Only files inside the model's own folder are read. The sheet gives the size of everything that was loaded.

`hold` poses the figure as its clip has it at that moment, and keeps it there. Without it, the figure rests as its file says.

The Landing's seat nodes face along +X at the height of the seat. A person exported with their feet at the origin, facing +Z, needs the turn and the drop above.

## What the engine cannot draw

The bench never fakes it. It prints a list, and puts the list under the sheet. [`stage.rs`](src/stage.rs) is the only file that decides what to ask the engine for. When the engine learns something, ask for it there and delete its line from `not_drawn`.

## Tests

```sh
mbx test --release
```

Two tests need a GPU, and are skipped without one. The first draws white cards and checks that the sun and the sky give them the light `look.json` asks for. The second checks that `time` draws the same picture as `shot`, with two models in different places. `--release` saves building the engine twice.
