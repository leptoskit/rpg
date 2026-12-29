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
of glTF `occlusionTexture` for indirect light. The repeating cloth UVs
describe the weave, so a unique shadow for each fold would need a second
atlas. There is no baked cloth occlusion.

The mouth lining, gums, tongue and teeth use 48 short rays per vertex
with the mouth closed. The eye uses the fraction of the opening beneath
the upper lid. Store these values and the root shadow of the hair as
coordinates on the same 32 × 4 visibility ramp. A material can use a
different UV set for this map than for its base colour.

```sh
build_dad() {
  timeout 640 blender -b -t 4 --factory-startup --python-exit-code 1 \
    -P art/blender/dad.py -- out/art --stage "$@"
}
build_dad sit
build_dad walk
build_dad sit1 --size 1024
build_dad walk1 --size 1024
```

Each build checks the serialized mesh budgets, the joint count, neutral
weights, helper exclusions and face controls. Its JSON report beside the
GLB gives triangle counts by mesh and shape names by part. Level 0 has
57 distinct face controls. Level 1 keeps 25 for the jaw, cheeks, lips,
eyes and brows. A control can move more than one part. Set it by name
on every part that has it. Do not depend on the order of targets.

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

## Checking the face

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
per channel. The beard check measures mean absolute coverage error in
each view. It fails at ten percentage points. Inspect the lip height,
catchlights and transition from temple to cheek as well.

The crop also writes three camera folders for the [look bench](../crates/rpg_look/README.md).
Use `portrait_front`, `portrait_three` and `portrait_side` at 828 × 1360,
828 × 1386 and 828 × 1224 respectively. The horizontal field and gaze
are held fixed between renderers. The bench uses its studio sky and
approximates the softness of the sun.

## Placement and animation

Place the origin on the ground below the pelvis. Forward is +Z and up
is +Y in glTF. The seated version includes the paddle, knife and shavings.
`Carve` animates the working smile, lowered gaze and blink over four seconds.
The grip and blade position stay fixed. The seated cloth settles against
the posed body before the covered skin is removed. Inspect the close camera
for chest intersections, the seam at the base of the neck and brow coverage.

`Walk` retains the captured travel and turn. The armature uses the motion
study's names and local axes. Dad's limb lengths set the inverse binds.
An analytic two-bone solve follows the cleaned ankle paths, lowers the
hips for reach and locks the ball of the foot through the pivot. The
contact intervals in the solve belong to this take at 30 Hz. Mark them
again for another take. The eight twist helpers, eyes and jaw carry no
skeletal animation channels.

The walk proof samples the skinned heel and forefoot vertices on every
frame. Its contacts report separates ball travel from heel travel in the
turn. A flat-foot centre can move substantially while the heel sweeps
around a planted ball. Inspect the turn on film as well as the numbers.

For a six-second check, run the following after the walking export.

```sh
timeout 880 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/film.py -- out/art/dad-real/dad_L0.glb --workbench
```

This needs FFmpeg with drawtext. Both panels use the same 90 samples,
starting at frame 14, every other frame of the capture. Each panel measures
1280 by 720 pixels. The camera follows a moving average of the pelvis.
Ticks stay in world space. The film identifies Workbench on the picture.
Omit `--workbench` for single-sample Cycles. Use the stills for colour. The full-body views use the Landing light.
The final front crop in the L0 walking sheet uses the turnaround's
broad sky light to check the brows.

The standing wrap starts as a flat cotton cut with an overlap at the front.
Blender settles it over a collision copy of the body. The pelvis, thighs and
calves carry the resulting folds. Three shape keys on the wrap add the lag
of the free hem and the lift over a leading shin. The weight channel in
`Walk` drives them. Recompute those weights if the stride or cadence changes.
The shoulder piece is a separate drape. Its ends tuck behind the waist.
