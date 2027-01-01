# Dad at the Landing

Use the [portrait setup](character-portraits.md) for the invented face,
the target crops and the three geometry archives. The captured walk comes
from the [motion study](research/motion.md). Put its cleaned Blender scene
at the path in [motion.toml](../art/blender/people/motion.toml). The build
checks the file digest before loading the armature and its action. Keep
the [MIT and Apache notices](../assets/notices/), both manifests and the
RoboMoCap attribution in `CREDITS.txt` with the GLBs. All generated files stay outside Git.

## Build and inspect

Use Blender 5.1. Run the [turnaround projection](character-portraits.md#projecting-skin-from-an-invented-turnaround)
once before the first build. Keep the mesh and warp files beside
`skin.npz` for the beard. The first build bakes the skin in neutral
coordinates. Later runs reuse maps at the same resolution until the skin
or geometry scripts change. The hair atlas is rebuilt from the portrait
curves. The cloth, paddle and knife are made in Blender.

Skin occlusion is a separate linear map, at most 1024 pixels square. Bake
it with 20 mm rays on the joined body in its standing bind pose, before
the groom or cloth is added. Keep the mouth closed. Read the red channel
of glTF `occlusionTexture` for indirect light. The cloth keeps its repeating
weave on UV0 and its two non-overlapping panels on UV1. After settling,
bake the folds with 60 mm rays into one 1024-square occlusion map. The
close material uses a tangent weave that filters away with distance.

Only bake contact shade that holds in every pose. Lighten any fold that
is dark only while standing. Check the lap in the engine with Dad seated
and his hands at rest. At full strength the standing bake left black
patches on his thighs after the folds opened. Dad uses glTF
`occlusionTexture.strength` of 0.24 for cotton and 0.46 for the hair
and beard. The five cloth shapes carry normal deltas so light follows
the fabric as it moves.

The mouth lining, gums, tongue and teeth use 48 short rays per vertex
with the mouth closed. The eye uses the fraction of the opening beneath
the upper lid. Store these values and the root shadow of the hair as
coordinates on the same 32 × 4 visibility ramp. A material can use a
different UV set for this map than for its base colour.

```sh
build_dad() {
  timeout 1800 blender -b -t 4 --factory-startup --python-exit-code 1 \
    -P art/blender/dad.py -- out/art --stage "$@"
}
build_dad walk
build_dad sit
build_dad sit1 --size 1024
build_dad walk1 --size 1024
build_dad sit2 --size 512
build_dad walk2 --size 512
build_dad sit3 --size 512
build_dad walk3 --size 512
```

When a scene is using the files, add `--output out/art/dad-release` to
each build. This stages the new versions beside the live directory. Run
the checks on those files before publishing the new ones.

Each build checks the serialized mesh budgets, the joint count, neutral
weights, helper exclusions and face controls. Its JSON report beside the
GLB gives triangle counts by mesh and shape names by part. Level 0 has
57 distinct face controls. Level 1 keeps 25 for the jaw, cheeks, lips,
eyes and brows. A control can move more than one part. Set it by name
on every part that has it. Do not depend on the order of targets.
Levels 2 and 3 use no expression shapes. The skin retains the same bind
skeleton at all levels. Level 2 weights the lower face to the jaw helper.
The level 3 walk drops finger tracks.

| Level | Max triangles | Skin atlas | Face shapes |
| --- | ---: | ---: | ---: |
| 0 | 80,000 | 2048 | 57 |
| 1 | 25,000 | 1024 | 25 |
| 2 | 8,000 | 512 | 0 |
| 3 | 2,500 | 512 | 0 |

[Vertex ordering](../art/blender/people/vertex_cache.py) changes only
the order of triangles within each primitive. It keeps the original
winding and vertex numbers, so both UV sets, weights and sparse shapes
continue to use the same indices. The log reports simulated FIFO misses
per distinct vertex for a 32-entry cache before and after ordering.
These numbers measure index locality. Use the engine to time a frame.

The round trip needs the Landing's `look.json` and `cycles_sky.exr` in
`out/art/landing-real`. It imports only the exported character into a fresh
scene. The sun, sky and exposure come from the Landing. The studio lacks
the shade of the roof and the bounce from the boats and sand.

```sh
inspect_dad() {
  timeout 420 blender -b -t 4 --factory-startup --python-exit-code 1 \
    -P art/blender/people/proof.py -- "out/art/dad-real/$1.glb" 600 12
}
inspect_dad dad_seated_L0
inspect_dad dad_L0
inspect_dad dad_seated_L1
inspect_dad dad_L1
```

## Standing and at two screen sizes

Put `target_05-dad-standing.png` and `target_05-dad-turnaround.png` in
`out/art/targets`. The standing check reopens the walking file, verifies
the skin settings and places Dad in the relaxed pose of the drawing.
Compare the roll, the overlap on his left and the fall of the hem from
all three angles. The stride picture shows the frame with the largest
distance between the ankles. Use the walking proof above to check both
clips for calf intersections, including the turns in the source take.

```sh
timeout 580 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/standing_proof.py -- out/art/dad-real/dad_L0.glb \
  --eyes --height 720 --samples 12
```

The eye sheet uses the portrait camera twice. Both shots render at their
own size, with the head approximately 400 and 65 pixels high. Check the
lid shadow, iris colour and glint against the matching front crop.

## Checking the face

To inspect the five expressions, load the actual walking file in the
rest pose and drive every part using the same named weights. For a
close shot, build the separate groom against that file. Substitute its
`Coils` and `Whiskers` meshes together, sharing the rig and driving the
whiskers with the same expression weights. The root of each eyelash,
eyebrow hair and whisker follows the skin under it.

```sh
timeout 580 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/acting.py -- out/art/dad-real/dad_L0.glb
timeout 580 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/close_hair.py -- out/art
```

Build the walking mesh first. The portrait check keeps its two pieces of
cloth, rebuilds the head and exports a separate static crop with more
curls at the silhouette. It reopens the file before drawing the three
views. Reserve this extra geometry for close shots.

```sh
timeout 880 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/groom.py -- out/art/dad-real \
  --label portrait --close --width 414 --samples 12 --check-skin --check-beard
```

The skin check compares mean display RGB on the forehead, cheek and
neck to the same windows in the turnaround. The limit is five levels
per channel. Also compare the red/green and green/blue ratios of those
three areas, the nose and the chin. Each ratio must be within five
percentage points of its reference. Check the ratio of lower lip to chin
brightness to the same tolerance. The beard check measures mean absolute
coverage error in each view. It fails at ten percentage points. Inspect the lip height,
catchlights and transition from temple to cheek as well.

The crop also writes three camera folders for the [look bench](../crates/rpg_look/README.md).
Use `portrait_front`, `portrait_three` and `portrait_side` at 828 × 1360,
828 × 1386 and 828 × 1224 respectively. The horizontal field and gaze
are held fixed between renderers. The bench uses its studio sky and
approximates the softness of the sun.

## Inside the Landing

The roof comparison uses the raw Landing and its sky from
`out/art/landing-real/terms-07`. It puts all the roots of the actor at
`dad_carve` and writes the corresponding engine shot beside the GLB.
For the compressed scene the shared textures and terrain must also be
present. The shared scene includes its water settings.

```sh
timeout 880 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/landing_proof.py -- out/art/dad-real/dad_seated_L0.glb
```

The seated cameras show the whole pose, the face and the tool in the
working hand. The standing test moves the actor and cameras together
43 cm right and 53 cm forward to clear the seat.

Use the placement in the scene directly. The loose log has already
moved clear of his shin in this revision.

## Placement and animation

Place the origin on the ground below the pelvis. Forward is +Z and up
is +Y in glTF. The seated version includes the paddle, knife and shavings.
`Carve` animates the working smile, lowered gaze and blink over four seconds.
The left hand holds the paddle. The right arm moves the blade along the
grain and lifts it on the return. For the seated wrap, start with the
same settled grid as for walking. Animate the hips and legs over one
second onto a collision hull of the chopping block. The ties follow
the pelvis. Let the cloth settle for two more seconds against the legs
and the block before removing covered skin. The wrist report checks
that the grip stays fixed, the cutting hand travels at least 25 mm and
both hands return to the first pose. The seated level 0 check also
measures the little finger against the wood and checks for intersections
between the paddle and the body. It measures how far the edge cuts into
the paddle and lifts on its return, excluding the loose shavings from the
wood surface. Inspect the close camera
for chest intersections, the seam at the base of the neck and brow coverage.

`Walk` is a travelling two-step cycle. The source interval is 155 to
191 inclusive at 30 Hz. The last eight intervals blend into 147 to 155.
The pelvis travels along glTF +Z, following the foot in contact with the
ground. The distance divided by the speed in `content/cast.toml` sets
the duration. Drive the phase by distance and subtract the forward
travel when placing the figure. `Walk take` keeps the original stop,
turn and travel at 30 Hz.

The armature uses the motion
study's names and local axes. Dad's limb lengths set the inverse binds.
An analytic two-bone solve follows the cleaned ankle paths, lowers the
hips for reach and locks the ball of the foot through the pivot. The
contact intervals in the solve belong to this take at 30 Hz. Mark them
again for another take. The eight twist helpers, eyes and jaw carry no
skeletal animation channels.

The walk proof samples the skinned heel and forefoot vertices on every
frame. Its contacts report separates ball travel from heel travel in the
turn. A flat-foot centre can move substantially while the heel sweeps
around a planted ball. For `Walk`, the separate `.cycle.json` report
measures each flat foot in world space over three continuous strides.
It includes the samples between successive keys and the stance across
the loop boundary. Each row gives the side, first and last sample
indices and maximum horizontal separation in millimetres. Check for
less than 5 mm of travel and an empty list of calf intersections.

For a ten-second check, run the following after the walking export.

```sh
timeout 880 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/film.py -- out/art/dad-real/dad_L0.glb --workbench
```

This needs FFmpeg with drawtext. The two 1280 × 720 panels show three
strides at game speed followed by three in slow motion. The camera moves
at constant speed within each section. The marks stay on the ground
at quarter-metre intervals across the loop boundary. The film identifies
Workbench on the picture.
Omit `--workbench` for single-sample Cycles. Use the stills for colour. The full-body views use the Landing light.
The final front crop in the L0 walking sheet uses the turnaround's
broad sky light to check the brows.

The standing wrap starts as a flat 154 × 91 cm cut of 200 g/m² cotton.
The 1 cm grid overlaps on the left front and settles around the body
for 2.5 seconds at 60 Hz. The upper 6 cm hold the simulated tie. Cut at
the fold and cover the edge with a separate 189.5 × 3.8 cm roll. Its
two turns cross on the left. Reuse the settled grid at every level. The cache depends on the pattern, collider and solver. The pelvis,
thighs and calves carry the resulting folds. At lower levels, a tangent normal map
records the difference between the settled lap and a smoothed version
of the same drape. Its second UV set is independent of the tiled weave.
Four shape keys on the wrap release the folds behind the heels as a step
begins, delay the free edge on either side and lift it over the leading shin. The weight channel in
both walking clips drives them. Recompute those weights if the stride or cadence changes.
The shoulder piece is a separate rectangle, 46.5 × 121 cm, gathered over
the left clavicle. Its ends tuck behind the waist.

## One seated shape for the adult library

Use the four walking exports above as inputs. Keep each input intact so
that its four walking cuts can be measured in the bind pose. The fifth
cut is fitted to the mean of `sit`. It uses the same panel and UVs as
the walk. The carving scene has its own pose, tools and drape.

Settle the front overlap over both knees with the hands clear. Then press
the palms and fingers into it. Save that one grid and the five joint
transforms at the fit. The smaller levels interpolate the grid and
restore the 154 × 85 cm thread lengths below the tie before undoing
the skinning transform. Measuring this fifth cut in bind space would
include the inverse thigh rotation in the error.

A slighter wearer of the same cut has more slack beside the thighs. For
Efiong, `lap_pose` takes `--profile efiong --fitted`. It then lays the slack
in broad folds against that wearer's own body, seated on the block. The
setting is off for Dad, whose files don't change. Efiong's settled lap still
cuts through itself at 480 crossings of its grid. The cloth doesn't collide
with itself yet, and the folds beside his thighs are jagged from close by.

The sash test casts from the skinned torso in the bind pose, both embedded
clips and every full-body action in the shared library. It removes a
triangle only if all three corners stay at least 30 mm inside the cloth
edge throughout. Small protrusions in the retained band are inset.
Rebuild the coverage for each level and whenever the actions change.

```sh
dad_tool() {
  script=$1
  shift
  timeout 2400 blender -b -t 4 --factory-startup --python-exit-code 1 \
    -P "art/blender/people/$script.py" -- "$@"
}
raw=out/art/dad-real
release=out/art/dad-ready
motion=out/motion/ready/adult_4.glb
mkdir -p "$release"
dad_tool lap_pose "$raw/dad_L0.glb" "$motion" "$raw/seat.npz"
for level in 0 1 2 3; do
  source="$raw/dad_L$level.glb"
  cover="$raw/sash$level.npz"
  dad_tool sash_cover "$source" "$motion" "$cover"
  dad_tool lap_shape "$source" "$raw/seat.npz" "$release/dad_L$level.glb" --cover "$cover"
done
dad_tool wrap_clips "$release/dad_L0.glb" "$motion" "$release/dad_clips.glb" \
  --keep idle idle_look walk_wrapped stop turn_left_45 turn_right_45 \
  turn_left_90 turn_right_90 sit_down sit sit_look get_up give take \
  give_sit take_sit carry_left carry_right grip_left grip_right
dad_tool motion_proof "$release/dad_L0.glb" "$release/dad_clips.glb"
dad_tool standing_proof "$release/dad_L0.glb" \
  --library "$release/dad_clips.glb" --clip walk_wrapped
dad_tool standing_proof "$release/dad_L0.glb" \
  --library "$release/dad_clips.glb" --clip sit --frames 0 270 --hands
dad_tool landing_proof "$release/dad_L0.glb" --library "$release/dad_clips.glb"
```

The final meshes have no embedded takes. Keep the study files to inspect
the original captured walk. Use `walk_wrapped` in the game, and turn
through 180° with two 90° turns. The regular walk, start, full turns,
pickup and put-down caught the hem. The seated exchanges still need
inspection at the fingertips. The Landing proof stages just `sit` in
the study folder for matching Cycles and engine cameras.

Use one copy of the resulting motion library for all four levels. Its
single triangle names the five controls. The mesh in each character file
carries the actual fabric. The ankle positions in the pelvis frame drive
the four walking controls. As both ankles rise toward the pelvis, the seated cut fades in. Joint
channels and the four additive hand clips retain their source samples.
Keep the credits, manifests and licence texts from the build beside
the final files.

The proof reimports the tracks on the dressed mesh. Its `.motion.json`
records the samples with shin intersections, the depth at the crossing
triangles and the maximum bend of the back edge. It samples equal blends
over 0.2 seconds from idle to the wrapped walk, that walk to stop, and
stop to a seat. It also checks the full left turn when present. For sitting actions it also records the
range of the nearest palm distances. A small gap alone cannot prove the
hand is resting naturally. Inspect the pose under the roof.

After resampling each cut, restore the warp and weft distances without
moving their UVs. The proof reopens the GLB and measures the lengths of
both sets of edges against the flat pattern on the original walking
cuts and basis. UV1 identifies the cut. The folded edge and loose yarn copy their
roots' coordinates and have no UV area. A missing set of threads or any
change over 3% fails the proof. The standing cuts of L2 and L3 are outside it:
see [below](#keep-him-the-same-at-every-switch). See the adjacent `.threads.json` for the
edge counts and the worst compression and extension of each cut. This
measures the authored shapes. It does not bound strain between keys or
after skeletal skinning.

## Carving with the dressed actor

Use the same four standing meshes and the same library for the whole visit.
The library keeps its original 20 actions and appends `carve`. The body
and the five cloth controls play at 30 Hz. The tools remain independent
objects. In glTF metres, set the actor 0.064 m along local −Z from
`seat_dad`, with feet at grade. The marker is 0.52 m along local +X
from the centre of the log, giving a horizontal distance of 0.524 m
after the offset. The bark under the marker is 0.4076 m above grade.

Enter at the end of `sit_down` or from `sit`. Start `carve` at zero.
At 1.5 s parent the paddle to `hand_l` and the knife to `hand_r`. Each
tool origin is its grip. Use the translation in `grips.json` in the
wrist frame with identity rotation. Repeat 1.5–7.5 s while working.
To finish, release at 7.5 s and play to 9 s before returning to `sit`
or starting `get_up`. The JSON also gives the actor-space transforms for
both hand-offs. The original sit supplies the small sway of the pelvis.

The game can aim his head and eyes at someone nearby during
`extras.glance` (4.4–5.6 s). The proof samples yaw up to 70° on either
side of actor forward and lifts up to 40° from the keyed angle. Away
from the pause, aim the eyes at the wood. The library has no gaze or
smile curves. The glance proof stages a look at the second seat on
temporary copies only.

### Rebuild the hand-off

Use the `dad_tool` function above, the uncompressed cotton exports and
the matching approved library. Use fresh output directories. Keep the
source library and the delivered notices together. The first pass fits
the beard before packing so the jaw, chin and moustache each keep their
own alpha threshold. The next passes fit the existing seated shape,
keep the skin under the two far cuts and fit the normals. Every level past
L0 gets its fringe last. Only L1 loses the covered tops of the knees.

```sh
cotton=out/art/boy-real/cotton01
source_dir="$cotton/shipping/dad"
work=out/art/dad-carve/build
game=out/art/dad-carve/shipping/dad
terms=out/art/landing-real/terms-07
mkdir -p "$game"
dad_tool carve "$source_dir/dad_clips.glb" "$work"
dad_tool whiskers "$work/raw" "$cotton/first/"dad_L?.glb
dad_tool hem_cover "$work/dad_clips.glb" "$work/draped" "$work/raw/"dad_L?.glb
dad_tool far_cover "$work/covered" out/motion/ready/adult_5.glb "$work/dad_clips.glb" \
  --actors "$work/draped/"dad_L[23].glb
cp "$work/draped/"dad_L[01].glb "$work/covered/"
dad_tool cloth_normals "$work/dad_clips.glb" "$work/fitted" "$work/covered/"dad_L?.glb
dad_tool fringe "$work/final" "$work/fitted/"dad_L[123].glb
cp "$work/fitted/dad_L0.glb" "$work/final/"
for actor in "$work/final/"dad_L?.glb
do
  timeout 500 blender -b -t 4 --factory-startup --python-exit-code 1 \
    -P art/gpu_textures.py -- "$actor" "$game/${actor##*/}"
done
cp "$work/"*.glb "$work/grips.json" "$source_dir/"*.txt "$game/"
(cd "$game" && shasum -a 256 *.glb *.txt grips.json > SHA256SUMS)
dad_tool carve_proof "$terms" "$work/final/dad_L0.glb" "$work" --sweep
for level in 0 1
do
  dad_tool motion_proof "$work/final/dad_L$level.glb" "$work/dad_clips.glb" \
    --only sit_down sit carve get_up
done
dad_tool motion_proof "$work/final/dad_L1.glb" "$work/dad_clips.glb" --folds
dad_tool carve_proof "$terms" "$work/final/dad_L1.glb" "$work" \
  --packed "$game/dad_L1.glb" --frame 189 --switch 2 6
```

For the other switch views use `--switch 2` on L0, `--switch 6 20` on
L2 and `--switch 20` on L3. Each stages the same log, ground, sun,
tools and actor in the generated look folder. Render the corresponding
`switch_2m`, `switch_6m` and `switch_20m` cameras with the look tool at
1080, 360 and 108 pixels square. These centre crops preserve the pixel
pitch of the Landing's 1080p wide camera. Inspect far contacts at that
scale. The close-up depth test alone rejects hidden overlaps on those cuts.

### Keep him the same at every switch

He changes level at about 4.5, 6 and 20 m. Four things used to jump there.

- **The hem.** 26 columns cannot fold what 74 gather at L0, and 16 still less.
  Settled alone they stood up in teeth, 5 cm deep at L2, and bared his shins. The two
  far cuts now lie on the near cut instead, so the hem hangs at one height.
  They skip the 3% thread check on purpose: a grid laid across gathers is up
  to 66% narrower than its yarn. `wrap.game_cut(restore=False)` does this.
- **The fringe.** L0's undyed yarn reads as one bright line. L1 carries it as a
  masked strip, L2 as 208 opaque teeth and L3 as an 8 mm band.
- **The shoulder.** Five pleats in 13 columns are three spikes. The far sash
  settles on L1's grid, and the coarse one lies over the crests.
- **His brows.** L1 keeps a third of L0's hairs, so `whiskers` draws each that
  much wider. L2 and L3 have none, so it paints them on the skin.

[far_cover.py](../art/blender/people/far_cover.py) then keeps his skin under the
far cloth in every clip. Skin that no frame bares sinks by up to 25 mm, and the
cloth rises only where that is not enough. It also covers the cloth with its
weights at zero, because the shared clips carry no cloth weights yet and the
engine takes them from the clip. Where a shin comes through the cloth for that
reason, as it does at L0, the frame's legs are left out: the cure is to write the
weights into the clips, not to inflate the cloth. The deep bends `lift`,
`set_down`, `pick_up` and `put_down` open his wrapper at every level, L0 included.

[dad_proof.py](../art/blender/people/dad_proof.py) fails on each of these faults.
Give `belt` crops from the game's engine, from 6 m at twice 1080p, L1 first.

```sh
shared=out/motion/ready/adult_5.glb
dad_tool dad_proof skin "$shared" "$work/dad_clips.glb" --actors "$work/final/"dad_L[23].glb
dad_tool dad_proof hem "$shared" --actors "$work/final/"dad_L?.glb
dad_tool dad_proof shoulder "$shared" --actors "$work/final/"dad_L[123].glb
dad_tool dad_proof belt engine_belt_L1.png engine_belt_L2.png
```

| Check | Limit | L1 | L2 | L3 |
| --- | --- | --- | --- | --- |
| Skin through the cloth, worst frame | 1 cm² | not limited | 0.32 cm² | 0.27 cm² |
| Hem from L0, standing and walking | 8 mm | −2.1, −1.2 mm | +2.4, +3.2 mm | +2.6, +4.1 mm |
| Deepest tooth in the hem | 30 mm | 25 mm | 14 mm | 20 mm |
| Shoulder outline from L1 | 8 mm, then 13.5 mm | | 5.1, 7.1 mm | 9.0, 10.7 mm |
| Triangles | 25,000, 8,000, 2,500 | 24,983 | 7,989 | 2,482 |

**Leave the skin sources alone to keep L0 as it is.** `bake.py` names the maps
after a hash of `dad.py`, `people/dad.py`, `work.py` and nine more, and the
normal bake is not the same twice. An edit to any of them changes every level.

### The fold report

The fold report counts each lap quad whose area normal opposes the sum
of its edge neighbours' unit normals. This can flag a deep pleat. Inspect
the rendered surface and the gap between layers before changing the cut.
