# `rpg-look`

Draws a scene through the game's own renderer, and puts it beside the target and the Cycles picture. Same camera, same sun, every time. Use it to show what an engine change does.

```sh
cd crates/rpg_look
mbx build --release
alias rpg-look="$PWD/target/release/rpg-look"

rpg-look shot landing --camera wide --size 1920x1080 --out out/engine_wide.png
rpg-look sheet landing --round 03 --before out/art/landing-real/engine_02_wide.png
```

`shot` writes the same bytes every time. Add `--plain` to leave the label off when you compare pixels.

`sheet` writes `engine_03_wide.png` and `engine_03_wide_sheet.png` for each camera, into the scene's folder or `--out`. An older picture is taken to be from the `wide` camera unless you say `--before waterline=engine_02_waterline.png`. Under the pictures are the export that was drawn, how the light was converted, and what is missing.

A picture's name starts with `target_`, `cycles_` or `engine_`, for what made it. Other names are refused.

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

## What the engine cannot draw

The bench never fakes it. It prints a list, and puts the list under the sheet. [`stage.rs`](src/stage.rs) is the only file that decides what to ask the engine for. When the engine learns something, ask for it there and delete its line from `not_drawn`.

## Tests

```sh
mbx test --release
```

One test draws white cards and checks that the sun and the sky give them the light `look.json` asks for. It is skipped where there is no GPU. The others need none. `--release` saves building the engine twice.
