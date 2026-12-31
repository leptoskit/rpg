# `rpg-look`

Draws a scene through the game's own renderer, and puts it beside the target and the Cycles picture. Same camera, same sun, every time. Use it to show what an engine change does.

```sh
cd crates/rpg_look
mbx build --release
alias rpg-look="$PWD/target/release/rpg-look"

rpg-look shot landing-real/terms-07/shared --camera wide --size 1920x1080 --out out/engine_wide.png
rpg-look sheet landing-real/terms-07/shared --round 03 --before out/engine_02_wide.png
rpg-look time landing-real/terms-07/shared --size 2560x1440 --without shadows
rpg-look open landing-real/terms-07/shared
```

`shot` writes the same bytes every time. Add `--plain` to leave the label off when you compare pixels.

Contact shadows are on by default. Add `--contact-shadows off` for a comparison with the same camera and light.
The log reports the setting, including when disabling HDR or smoothing over time makes contact shadows unavailable.

`sheet` writes `engine_03_wide.png` and `engine_03_wide_sheet.png` for each camera, into the scene's folder or `--out`. An older picture is taken to be from the `wide` camera unless you say `--before waterline=engine_02_waterline.png`. Under the pictures are the export that was drawn, how the light was converted, and what is missing.

A picture's name starts with `target_`, `cycles_` or `engine_`, for what made it. Other names are refused.

`open` flies around the scene in a window. The keys are on the screen. `V` prints where you are as a camera you can paste into `look.json`.

## Time

`time` draws off screen for 36 seconds and gives the GPU's time for the frame and for each pass, in the export as it is now. It always times 1707×960 and 1280×720 as well as the sizes you ask for. `--without` takes turns with and without one thing, and gives the difference:

| `--without` | Leaves out |
| --- | --- |
| `shadows` | The sun's shadows |
| `post` | The HDR picture and its tone curve. The engine then draws a simpler water too |
| `over-time` | The smoothing of edges, hair and nets over many frames. Four samples in a pixel take its place, or none in a scene with water |
| `local-exposure` | [Local exposure](#local-exposure) |
| `water` | The water, and what it draws the scene again for |
| `sky` | The sky behind the scene. It lights the scene all the same. Water paints over it, so time this without water |
| `outdoors` | The sky, with its light, its reflections and its haze |

It gives the difference twice. The first is between all the steady frames. The second, *turn by turn*, holds each turn against the one right after it. A busy spell slows both, so trust the second one on a busy machine, and look at how wide its 90% is.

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

A scene is a folder with a `look.json`. `landing` means `landing-real` in the nearest `out/art`, here or above. A path with a `/` starts there too: `landing-real/terms-07/shared` is the newest Landing. Name another place with `--art <folder>`, or give the scene's own folder instead of its name. `out/` is not committed, so in a worktree point `--art` at the checkout that has it.

A new scene or camera is a new file or entry, and no code. `look.json` holds the model, the cameras, the sun, the [sky](#sky), the exposure, the tone curve and the [water](#water). Paths start at its folder, directions are glTF's, and `fov_degrees` is from top to bottom. A missing or impossible value is named, and nothing is drawn.

A camera's `target_image` and `cycles_image` can be left out, and the sheet then has no such panel.

To stand other models in the scene, list them. `at` is a node of the scene's model:

```json
"figures": [
  { "model": "../dad-real/dad_seated_L0.glb", "at": "dad_carve", "hold": { "clip": "Carve", "seconds": 0.8 } }
]
```

A model can hold its textures and geometry, or name files beside it, in PNG, JPEG or KTX2. Only files inside the model's own folder are read. The sheet gives the size of everything that was loaded.

`hold` poses the figure as its clip has it at that moment, and keeps it there. Without it, the figure rests as its file says.

The Landing's seat nodes stand on the ground and face along +Z, as people are exported, so a person needs nothing more. For a node that differs, `offset` moves the figure in metres along the scene's axes, and `turn_degrees` turns it about the vertical, counter-clockwise from above.

## Sky

`sky.file` is the picture that Cycles used. The engine draws a sky of its own, and lights the scene from it, only when `sky` also has a `draw`:

```json
"sky": {
  "file": "cycles_sky.exr",
  "draw": {
    "zenith": [0.15, 0.2384, 0.4233], "horizon": [1, 0.624, 0.2542], "zenith_height": 0.192,
    "cloud": [0.9047, 0.5711, 0.3325], "blend": 0, "glow": [1, 0.49, 0.063], "ground": [0.2, 0.16, 0.11],
    "visibility": 2810, "haze_light": 0.3
  }
}
```

- These are the fields of the engine's `Sky`, by the same names. Colours are linear, and only how they compare matters.
- How bright it is comes from the rest of the file, in lux. One of Blender's units is 2,170 lux. `power_cycles` gives the sun, and `sun_to_sky_ratio` the sky.
- `exposure_ev` is Blender's exposure for this place, and becomes `ev100`. Nothing is exposed again after that.
- `haze_start` can be left out, and is then 0, as in real air. A haze that begins further away leaves what is close by clear.
- Without a `draw`, the engine's built-in studio lights the scene, and grey stands behind it.

## Water

`height` and `outline_xz` in `water` say where the water is, for a list of what is missing. The engine draws it only when `water` also has a `draw`:

```json
"water": {
  "height": -0.82, "outline_xz": [[-110, 25], [110, 25], [110, -155], [-110, -155]],
  "draw": {
    "bed": "landing_ground",
    "centre": [1.5, -18], "span": 24,
    "current": [0.17, 0.04], "wind": [1.2, 0.3], "swell": 0.006,
    "posts": [{ "at": [4.29, -7.04], "radius": 0.06 }],
    "hulls": [[[3.1, -9], [3.8, -8], [4.5, -9], [3.8, -16]]],
    "optics": { "scatter": [0.15, 0.1, 0.04] },
    "seconds": 6,
    "contacts": [{ "seconds": 5.2, "at": [2, -12], "radius": 0.1, "speed": -1.2, "velocity": [0.8, 0] }]
  }
}
```

- Pairs are x and z, in metres or metres a second. `posts`, `hulls`, `optics` and `contacts` can be left out.
- `bed` is what the names of the ground's parts start with. Their heights are read once. Where the ground stops, the water is deep.
- `centre` and `span` are the square where things mark the water. It is 384 cells across, so a small one shows finer ripples.
- A hull is 3 to 16 corners where a boat meets the water, in order. There can be 8 hulls and 16 posts.
- `optics` changes single fields of the engine's `Optics::TIDAL_CREEK`, by the same names.
- The picture shows the water `seconds` after it starts. A contact marks it before then: `speed` is upwards, so a foot going in is less than 0. List several along a path for a wake. Inside a hull, or on dry ground, it leaves nothing.

The water reflects the sky file, which must be an equirectangular `.exr` in linear light and in the sun's units, with −Z in the middle. It also paints that picture behind the scene, over the engine's own sky, and takes no haze.

`open` shows no water, because the engine's window has no call for it. The bench does not hide a water mesh that a model brings: export the scene without one.

## Smooth edges

Every picture is smoothed over time, as in the game: `shot` and `sheet` draw the finished picture, which takes 64 frames. It shows hair, nets and leaves as they look when nothing moves. While they move they are a little softer, so judge that in a film of the game.

## Local exposure

Under a sky, shade is lifted and bright parts are held back, each by how bright its surroundings are. The engine and [`local_exposure.py`](../../art/blender/place/local_exposure.py) use the same formula, so a Cycles picture that went through it has the same light. The label on each picture says whether it has it.

For a Cycles picture without it, turn it off here too: `--local-exposure off` for one run, or `"local_exposure": false` in `look.json` for good. In the studio it is off unless you ask for it.

The usual curve was fitted to open ground: it lifts shade by up to a stop and a half, and holds bright parts back by an eighth of a stop. A place that it does not suit gives its own in `look.json`. Under a forest roof a patch of sun is sixteen times as bright as the shade round it, so the Spring has:

```json
"local_exposure": {
  "curve": [[-2.75, 0.75], [-1, 0.22], [-0.6, 0], [1, 0], [2.5, -1.2], [4, -1.5]],
  "limits": [-1.5, 1.5]
}
```

Each point of `curve` is how many stops the surroundings are above middle grey, and how many stops things are lifted by there, from the darkest to the brightest: two to eight points, in straight lines between them and level beyond the ends. `limits` is the most that anything is changed by, down and up. `local_exposure.py` reads the same field. `--local-exposure on` keeps the scene's curve, and `off` draws without any.

## What the engine cannot draw

The bench never fakes it. It prints a list, and puts the list under the sheet. Anything else a reader must know to judge the pictures goes in `notes`, a list in `look.json` that is printed as written, above the list. [`stage.rs`](src/stage.rs) is the only file that decides what to ask the engine for. When the engine learns something, ask for it there and delete its line from `not_drawn`.

## Tests

```sh
mbx test --release
```

Three tests need a GPU, and are skipped without one. The first draws white cards and checks that the sun and the sky give them the light `look.json` asks for, in the studio and outdoors. The second checks that `time` draws the same picture as `shot`, with two models in different places. The third drops a stone in water, and checks that it leaves the same mark every time. `--release` saves building the engine twice.
