# The shore things

Four small things that he steps on, kicks, draws with and plants. They are one pack, `out/art/quest-things/shore-01`, beside `quest-01`.

| Thing | File | Triangles near, middle, far | Draws | Pivot |
| --- | --- | --- | --- | --- |
| Four stepping stones | `stepping_stones` | 4,880 / 1,552 / 336 | 1 | The middle of the first stone, at still water |
| A whole seed pod | `seed_pod` | 2,172 / 732 / 160 | 1 | Its middle. It rolls about X |
| A split seed pod | `split_pod` | 4,944 / 1,518 / 432 | 2, then 1 when far | Between the halves |
| Loose silk | `white_fluff` | 1,008 / 552 / 240 | 1 | Where the pod split |
| Mum's burnt stick | `burnt_stick` | 5,056 / 1,252 / 279 | 1 | Its middle |
| The tide twig | `tide_twig` | 2,285 / 636 / 174 | 1 | Where it enters the mud |
| The leaf Uyai plants | `planted_leaf` | 1,208 / 308 / 44 | 2, then 1 when far | Where the stalk enters the mud |

`desktop` and `web` hold the same models with different maps. Keep the files of one folder together, because the models share them. `shore_things.json` has the names, pivots, sizes and states below, for the game to read.

## Change the level by size on screen

The game compares `size / (2 × distance × tan(fov / 2))` with a share of the picture's height. Use the village's own shares, 0.075 and 0.04, and give these sizes instead of the box round each model:

```toml
[[detail.exception]]
nodes = "stepping_stones"
size = 0.34
max_level = 2

[[detail.exception]]
nodes = "burnt_stick" # and each of the other small things
size = 0.17
max_level = 2
```

Through the 40.2° lens, a small thing changes at 3.1 m and 5.8 m, and the stones at 6.2 m and 11.6 m. We drew both levels from each of those distances at 1440p, and could not see the change. There is no fourth level.

A box would be wrong here. The stones are one node, 3.8 m long, and would stay at full detail until 70 m. The mud round the leaf and the hairs of the split pod are left out when far, so expect one node there, not two.

## Play them

- **Stones.** They run from the origin towards −Z, four of them, and `stones` gives the middle, half size and height of each. The wet line and the moss are painted for water at Y = 0. For `wet` and `soaked`, multiply base colour and roughness by the pair in `wet`, then ease back to `dry`.
- **Whole pod.** `hull` is a small convex shape for the physics. The stalk is left out of it, so that it cannot prop up a rolling pod. When it splits, swap it for `split_pod` and `white_fluff` at the same place.
- **Stick.** The burnt end points to +X. The key `Worn` goes from 0, fresh from the fire, to 1, worn blunt. Raise it a little with each drawing.
- **Twig and leaf.** Stand both with the pivot on the mud. Each brings its own ring of pushed-up mud.

## The silk

The wool in the pod is painted, not modelled. [wool.py](wool.py) lays 130 tufts over each other in each half, once, into the pod's own opaque map, and lifts the mesh to match. Only 38 sprays of hair and one caught tuft are see-through. They are the node `floss`: blended, so draw it after everything solid. It writes no depth.

An earlier version made all the wool from see-through cards. Its outline was a little softer, but it cost about 4.7 ms for one pod, because the engine lights every clear layer in full. This one costs, on an M2 Max at 2560×1440 with the pod 0.35 m away:

| View | The hairs cost |
| --- | --- |
| The game's lens, 40.2° | 0.17 ms |
| A 27° lens, so that the pod fills the picture | 0.24 ms |

To measure so small a cost we stood 16 pods in one place, timed `scene_main` with and without `floss` in turns of a few seconds, dropped the turns in which the GPU was busy with something else, and divided by 16.

If you add clear cards anywhere, cut them close to their fibres. Empty corners cost as much as wool.

## Build it

You need Blender 5.1, KTX-Software 4.4, gltfpack 1.3 and ImageMagick. The scripts read two scans from the Landing in `landing-real/terms-11`, and fetch [one more](../../../assets/shore-scans.json). Each is checked against its hash. All are CC0, and their credits are in [the catalogue](../../../assets/catalog.toml).

```sh
blender -b --factory-startup -t 4 --python-exit-code 1 \
  -P art/blender/quest_things/shore_pack.py -- out/art out/art/quest-things/shore-01
```

This takes about two minutes and wants a new folder. It paints the maps, exports three levels of each thing, and stops if a file is over its limit, starts with a key pressed, or has lost its cut-outs, its blending or the light that comes through it.

Look at what you packed before you seal it. This draws the packed files themselves, at the distance of the drawing, from 0.8 m and from 2.5 m:

```sh
blender -b --factory-startup -t 4 --python-exit-code 1 \
  -P art/blender/quest_things/shore.py -- out/art out/art/quest-things/shore/look \
  --bench path/to/rpg-look --packed out/art/quest-things/shore-01/desktop
```

Without `--packed` it draws the unpacked models in Cycles as well, and makes the sheet beside `target_shore_things.png`. Then run the first command again with `--seal`. It writes `locked.sha256`, and refuses a pack that has one.

## What is not done

- No hand holds these yet. The pack has no grips.
- The maps take 21 MB on desktop. The stones need 12.6 MB of that, for 2K colour and normals, because one stone fills the picture when he crosses.
- We timed the silk on one desktop GPU. We have not timed the web pack.
