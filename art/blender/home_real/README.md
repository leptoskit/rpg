# Home in the last light

The track ends at the boy's house. The view from the path is `arrive`.
The view at his eye height is `wall`. Use the two sunset targets for Home.
They are references only. The houses, paint, thatch and plants are meshes
and materials. The sky, sun at 247° and 5° elevation, haze and exposure
come from the Landing. The review uses the same local exposure in both views.

## Put it in the village

One metre is one unit. For village coordinates (x, y, z), use
(x − 75, z, 117 − y) in the Home glTF. The yard is 1.30 m above the
Landing datum. Read `placement.json` for the anchors and `look.json` for
the cameras. Hide the seven meshes flagged `home_preview` on the Landing
when Home is present. Their names are `clay beyond home preview`,
`tussocks home preview`, `forest behind home preview`, `forest trunks home preview`,
`compound_walls`, `compound_veranda` and `compound_thatch`.

Use the tops of the 24 `home_ground_i_j` tiles and `verge` for ground
height. The 53 points in `home_join.json` run along x = 62 from y = 104 to
130. The first 1.5 m take up the rise. The clay blends into the yard over
4.7 m. Use `step` for both verandas, 0.15 m above the yard. The north return
is 0.14 m high. The west step starts near x = 65.71. The west door is at
x = 67, y = 111.98 to 113, with the lintel at z = 2.21. The cook house door
is at y = 106.8, x = 66.6 to 67.8. Allow for the posts on each side.
The wall surfaces are `walls`, `painted_wall` and `wall_clay`.
Use `posts` for the timber. These are surface meshes. No physics bodies
or navigation data are included.

The goat walks on `home_roof` from (80, 121, 5.8) via (69, 121, 5.8)
to (69, 117.6, 5.8). The separate fitting mesh `roof_edge.glb` uses the
last point as its origin. See `roof_edge.json` for the measured offsets
from each anchor to the thatch and for both slopes. Keep this fitting
mesh out of the scene.

## Hands and paint

Keep all three wall meshes visible. Change only the colour, normal and
ORM maps on `wall_clay`. Use the three filenames for that state in
`placement.json`. The one-metre patch is centred on (67, 118, 0.9).

| State | What appears |
| --- | --- |
| `dry` | Bare clay at the start |
| `wet` | Four sweeps of fresh slip |
| `pressed` | A shallow dent while the hand is down |
| `printed` | The boy's 14 cm print |
| `two_prints` | The first print and a 9 cm print 10 cm south and 10 cm down |

The prop origins stay fixed across all four levels. Attach `white_bowl`
to the hand for `paint_bowl`. Hide its resting copy while held. Its origin
is the centre of its base. The brush has its own grip. The other movable
nodes are `charcoal_bowl`, `stool`, `water_jar`, `small_jar`, `mat`,
`cooking_pot`, `hearth_1`, `hearth_2`, `hearth_3` and `fire`.
The fire mesh is fuel and ash. Smoke, people, hens, grips and changes
of state are up to the game.

## The room and back path

Home 03 adds seven movable nodes. Each has an anchor of the same name
in `placement.json`. The two water pots are `room_water_pot` and
`room_small_pot`. They sit on the floor with `room_basket`, `sleeping_mat`
and `room_stool`. The wrapper hangs from the middle pair of `room_pegs`.
Lift `room_wrapper` by its top edge. The pegs stay on the wall.

The footpath in `verge` follows the ground across the join. Keep the
Landing bank in place. Home reads its heights, grain and clay colour
when built. The fence shares `shade_tree` and the planting shares
`canopy` and `forest`. The camera check measures the closest leaf
triangle at the tree stop, including the corners of the distant plants.

## Build outside Git

Use Blender 5.1, Python 3.14 for the final audit, ImageMagick, gltfpack
and the KTX tools on PATH. Use one Blender at a time. Start in the repo
root with the sealed Landing and Square. Their scan records are in
`assets/landing-scans.json` and `assets/woodland.json`. Home uses those
same inputs. The two labelled targets and their `targets.sha256` live in
the Home sunset folder. Use fresh directories for each build.

```sh
set -e
A=out/art
R=art/blender/home_real
T=$A/landing-real/terms-10
Q=$A/square-real/clay-root
H=$A/home-real
D=$H/review
F=$H/release
E=out/engine/look-contact/rpg-look
mkdir "$D" "$F"
cp "$H/sunset"/{target_home_*.png,targets.sha256} "$D/"
(cd "$D" && sha256sum -c targets.sha256)
cp "$T"/{woodland_*.png,compacted_*.png,dry_clay_*.png,damp_clay_*.png,wet_silt_*.png} "$D/"
cp -RL "$Q/scans" "$D/"
cp "$Q"/{ceiba_*.png,leaves.png,split_fibre.png} "$D/"
home_blender() {
  timeout 760 blender -b --factory-startup -t 4 --python-exit-code 1 -P "$R/build.py" -- "$@" --landing "$T"
}
home_blender "$D" bake
home_blender "$D" ridge
home_blender "$D" approach
home_blender "$D" render --gpu --width 1672 --samples 16 --review
home_blender "$D" export --review
for k in arrive wall; do
  timeout 90 "$E" shot "$D" --camera "$k" --size 1672x940 --out "$D/engine_$k.png"
  timeout 35 magick "$D/target_home_$k.png" "$D/cycles_$k.png" "$D/engine_$k.png" +append "$D/engine_${k}_sheet.png"
done
cp -R "$D"/{scans,terrain} "$F/"
cp "$D"/{*.png,ground.json,rim.json,home_join.json,targets.sha256,roof_edge.glb,roof_edge.json,cycles_sky.exr} "$F/"
for level in 3 2 1 0; do
  home_blender "$F" export --level "$level" --state dry
done
home_blender "$F" pack
timeout 610 python3 "$R/proof.py" "$F" "$D" "$E"
timeout 370 python3 "$R/finish.py" "$F" --seal
(cd "$F" && timeout 75 sha256sum -c locked.sha256)
```

`--review` includes the track and starts wet. Shipping sets omit the
track and start dry. Use `shared` on desktop and `web` in the browser.
`sizes.json` measures each default level. `transfer.json` adds placement
and the other twelve wall maps. Both count independent zstd streams.
The desktop check uses L0 and the web check uses L1. The seam check
reads the float positions and normals in each uncompressed export.
It checks all 53 points on the path side and the height along the
north and south banks. Look for light under the bank in views 06 and 17.

## Fit the prints to the boy

Use the left hand of the shipping boy from `cotton01`. The bake checks
the model hash before posing the fingers. Keep the MHR credits and
notices that ship with the boy. For a full build, put the model at the
path below or pass `--boy` to the bake.

For the sealed `home-01` set, load the twelve maps and `placement.json`
from `home-01b` first for both desktop and web. Everything else, including dry clay,
comes from the base set. Check both locks. Never copy over the base.
The central half metre has 1024 normal samples across it. The full
normal map is 2048 square. The dry surround repeats a sample across a
4 by 4 block. Colour and ORM stay at 512. Load one state at a time.
Uyai runs round the two of them to `wall_beside_him`, then steps back
to `see_the_prints`. The bake reads the mark sizes and offset from the
village file and checks for a gap between the hands.

To repeat the comparison use a fresh patch and work folder. Put the
four-panel `target_prints.png` in the work folder. Use Python with
NumPy for the engine step and Python 3.14 for the seal.

```sh
F=$H/home-01
D=$H/last-light
N=$H/new-patch
W=$H/new-review
Y=$A/boy-real/cotton01/shipping/boy/boy_L0.glb
prints_blender() {
  timeout 460 blender -b --factory-startup -t 4 --python-exit-code 1 \
    -P "$R/print_review.py" -- "$1" "$F" "$D" "$N" "$W" --boy "$Y"
}
prints_blender bake
timeout 380 python3 "$R/print_review.py" engine "$F" "$D" "$N" "$W" --engine "$E"
prints_blender cycles
timeout 90 python3 "$R/print_review.py" sheet "$F" "$D" "$N" "$W"
timeout 60 python3 "$R/print_review.py" seal "$F" "$D" "$N" "$W"
(cd "$N" && sha256sum -c locked.sha256)
```

Read `engine_prints.png` across each row from target to Cycles to
engine. Both cameras face east from 60 cm away. The smaller hand is
on the sunny side. People can still shade it as they move. The relief is in the normals. It casts no silhouette.

## Walk round Home

Use `home-02` on its own. It includes the four touched states from
`home-01b` at full resolution in both sets. The upper roof uses the same
palm fibres as the eaves. Six rows overlap on each long slope. Narrow
poles and ties cover the sides of the ridge. Fit feet to the bearing
poles with the new strip. The leaves below them changed.

The broom fans out at the end of each stroke. Dust and scraps of leaf
catch there. The prints cross the strokes on the way to the door.
Check them in `game/engine_sweep.png` at 1920 by 1080.

Put the hen target in a fresh work folder. Use Python with NumPy for
the following commands. The track comes from the review folder. Only
the two goat cameras include the goat. They keep the original exposure.

```sh
F=$H/home-02
G=$A/goat-real/shipping-2
W=$H/round
for view in goat game walk sheet; do
  timeout 900 python3 "$R/yard_review.py" "$view" "$F" "$D" "$G" "$W" "$E"
done
```

The first six rows of `engine_around.png` turn from east by 60 degrees
at a time. The last row looks up from the yard three times, then along
the ridge. Read the notes against the frame numbers. Compare
`engine_roof_comparison.png` with the bottom half of the hen target.

For Home 03, use the same 40 cameras with the track from `terms-10`.
Run `walk` with a fresh work folder. Inspect the frames, then run
`around` with the same paths. Add one `--fault` per note, up to five.
This writes `engine_around.png` without the goat comparison.

For a model release after the walk, run the same four exports and
`pack`. Use `finish.py "$F" --seal-models` to check both sets and lock
the game files. Keep the track, pictures and review settings outside
the release. The three distant palms share bark and leaf draws with
the shade tree. Their fruit keeps three separate pivots.
