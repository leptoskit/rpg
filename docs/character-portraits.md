# Building a character portrait

Start with the invented person's turnaround. Copy [Dad's settings](../art/blender/people/dad.py)
to a sibling module and pass its name to `--person`. It owns the three
sets of pixel marks, camera guesses, target pictures and crops, weak size
constraints, body coefficients, age, tooth width, beard, hair and the final
offsets in millimetres. Keep the character's name unique. Each gets a
separate output folder. Age scales forehead creases and scars. Replace the
adult proportions and dentition for a child. Age alone cannot do that.

Use Blender 5.1, NumPy as bundled with Blender, and ImageMagick 7 with
DejaVu Sans for labelling and joining ungraded frames. Copy the target
pictures to `out/art/targets/`. Place the three geometry archives at the
paths in [sources.toml](../art/blender/people/sources.toml). Verify their
SHA-256 values, then extract each into its own empty `x/` directory beside
the archive. The build checks the archives and copies all three licence notices
and credits beside the results. No scripts from the archives run.

```sh
portrait() {
  timeout 480 blender -b -t 4 --factory-startup --python-exit-code 1 \
    -P art/blender/person.py -- out/art --person dad --stage "$@"
}
portrait fit
portrait warp --width 780
portrait eyes --views eyes --width 512 --samples 24
portrait skin --views lid cheek lip --width 512 --samples 64
portrait hair --views front landing --width 500 --samples 26
portrait laugh_clay --width 460
portrait teeth --pose laugh --width 568 --samples 32
portrait laugh --width 500 --samples 26
portrait expressions --width 360 --samples 16
portrait hands --width 508 --samples 16
```

Each command rebuilds from the same source. `--label` preserves earlier
iterations. Inspect the labelled `cycles_*.png` sheets in `out/art/dad-real/`.
Only the undenoised detail crops show whether the pore pattern survived.
Keep proofs, assets and derived caches outside Git.

## What can move

1. **Fit.** Mark only visible points, in original pixels. The first 68 use
   ICT order. Keep the 13 additional surface indices in order, even for
   missing observations. Fit one identity within ±2.5 standard deviations
   per coefficient and three perspective cameras at 1.32 m. Give the
   inconsistent profile half weight. Align brow and ear before the nose.
   Dad's largest coefficient was 2.31.
2. **Warp.** The 3D biharmonic fit pins eyes, jaw and ears. Limit residual
   control displacements to 6 mm, or 10 mm at the lips. Adjust
   `relief(p, d)` in the settings only after half-strength overlays and
   raking light. Local Gaussian pushes distorted the skull. One smooth
   field shared by skin and mouth kept the arch inside the face. Mean
   reprojection errors on Dad's fit marks were 1.63, 2.42 and 4.13 mm
   at the eye plane. The profile still disagrees at the ear.
3. **Eyes.** Aim both globes at a single point. Check the 5.1 mm iris
   radius, lid contact, warm shadow above the cornea and moist lower rim.
   A long strip light left an artificial bar across each iris.
4. **Skin and hair.** Keep masks in neutral rest coordinates. Pores vary
   by region. Strand roots follow the posed mesh. Dad has 4–6 mm coils,
   a broken hairline and 4–8 mm brow hairs. Filling the brows uniformly
   hid the skin. Use `HAIR = None` or `"tight_coils"`, and set `BEARD`
   independently.
5. **Smile.** The lip roll in [expression.py](../art/blender/people/expression.py)
   scales with mouth width and follows the two smile channels. Inspect the
   25%, 50% and 75% clay crops before shading. Look for teeth crossing the
   lips, dark corners, raised cheeks and a visible sliver of iris. Keep
   tooth variation small, about a degree of turn and 0.17 mm of offset.
   Inspect neutral and laugh at identical camera and exposure in both lights.

**Surprise.** Never show white both above and below the iris. Keep the
jaw opening to about a finger's width at most. Lift the brows and let
the lips part slightly. For fear, build intensity through the eyebrows,
breathing and posture while keeping the same limit on the eyes.

The portrait uses metres, Z up and negative Y forward. ICT and MHR use
Y up and positive Z forward. Keep source indices through the neck bridge.
The [anthropometry study](https://discovery.dundee.ac.uk/ws/files/76389159/Facial_Anthropometry_Measurements_Using_3D_Stereophotogrammetry_Analysis_Among_Nigerians.pdf)
informed Dad's size constraints. [Code My Crown](https://www.unilever.com/files/code-my-crown-dove-unilever-guide.pdf)
informed the groom. No guide assets are included.

## The boy

[His profile](../art/blender/people/boy.py) uses the invented turnaround and
laugh. The portrait ends at the neck. Keep him dressed in every longer
shot and export, with the wrapper tied on his left shoulder. Only a smooth
support belongs under it.

Run the commands above with `--person boy` in the function and omit
`hands`. The output is in `out/art/boy-real/`. For the laugh use
`portrait laugh_clay --views straight angle side detail --width 478`, then
`portrait hair --pose laugh --views straight angle side detail shade landing --width 478 --samples 20`.
The angle and detail share one perspective camera and use crops from
`target_04-boy-laughing.png`. Put `target_04-boy-laughing-front.png`
beside it for the straight view. It is a second invented picture of the
boy. Use it to constrain proportions, allowing for differences between
the pictures in the teeth and the creases.

1. Fit the adult identity first. Centre the result between the eyes.
   Before the residual warp, apply one smooth displacement field to the
   entire head. Its symmetric control cage sets a large cranium relative
   to the face, low bridge and brow, shorter jaw, fuller cheeks and
   narrower throat. Keep the fitted asymmetry and place the spherical
   eyes at 95% of their fitted diameter. Retain the scan's eyelid margins
   and move both lip loops as a group. Check the outline and the bow
   before judging the smile. In a 478 px crop the neutral mean error was
   3.43 px on 22 front marks and 3.29 px on 16 profile marks. Check
   cheek and jaw surfaces under side light too. A close fit at the marks
   can still leave ridges between them.
   Fit the four portrait cameras before correcting the contours. In the
   neutral pose keep the original cheek depth where the surface faces the
   lens. Apply the width correction as it turns away. To test the result,
   cast rays along the front axis at 1 mm intervals, 26–46 mm each side
   of centre and 22–51 mm below the eyes. The cheek at each point should
   lie in front of the midpoint between samples 6 mm above and below.
2. In [mixed_teeth.py](../art/blender/people/mixed_teeth.py) keep six
   teeth per quadrant. The new upper centrals have three shallow ridges
   and a small gap. Their neighbours sit higher in the gum. The milk
   canines and molars are smaller and rounder. Keep four lower incisors.
   Shape the crowns and gum margin before moving the jaw. Keep the
   tongue behind the lower teeth and the cheek lining against the arch.
3. [Fit the laugh](../art/blender/people/boy_laugh.py) using the ICT
   channels directly. A projected mark constrains a 3D point to a ray.
   Solve both cameras in millimetres, giving the front view and the lip
   edges more weight. Penalise movement away from the scanned blend on
   every surface vertex. Limit jaw opening and upper lip roll. Fit the
   height of each upper crown from both cutting edges and keep the gum
   behind the lip. A separate tongue motion follows the jaw. Release the
   resting lip roll and lid adjustment as the laugh comes in. The cheek
   and jaw outline fit stops outside the mouth corners.
4. The scratch follows his right cheek in rest space. Look for single
   6–8 mm coils outside the shorter, denser curls and finer regrowth
   along the temples in both lights. Check for gaps between brow hairs.
   Use the same high-frequency brightness residual for relief and
   roughness. Suppress the moles and scratch in relief. The object's
   `laugh` value brings up [fine creases](../art/blender/people/skin_detail.py)
   below the lids, across the nose and beside the mouth. Check them at
   rest and in the full laugh.
   For [projected skin](#projecting-skin-from-an-invented-turnaround),
   use `--person boy` in both commands. Register the turnaround at
   478 × 573 per view. At native resolution the detector can mistake
   his near ear for a second face. Keep these approved neutral close-ups
   in `out/art/targets/` beside the turnaround.

   | Face target | Crop in the 478 × 573 panel | Mean landmark error |
   | --- | --- | --- |
   | `target_boy_face_front.png` | 296 × 417 at (103, 129) | 0.55% |
   | `target_boy_face_three.png` | 296 × 391 at (142, 149) | 0.35% |

   Only accept a sharper target of the same invented child if the face
   spans at least 1,000 pixels and the mean error against its source crop
   is below 1.5% of face height. For a direct comparison resize the
   close-up to the crop's size before running `face_match.detect`.
   The front supplies the moles, fine relief, resting lip colour and
   the one scratch. Release the lip adjustment through the laugh.
   The three-quarter supplies broad colour at the near temple, cheek
   and jaw. Mask out hair, brows, eyes and lashes. Keep bright specks
   and highlights out of pigment. Check the neutral crops first with
   `--stage hair --project-skin --views brow eye cheek smile --width 520`.
   These are windows on the neutral front camera. For one pixel per
   source column, use widths 506, 462, 498 and 792 respectively in
   separate runs. The sheet scales the target height to the corresponding
   camera window. In `smile` check the visible crease from corner to
   corner (350 px), the two peaks, the central dip and the lower edge
   within 10 px of their counterparts. Follow the inner corners when
   widening the mesh. The outer loop extends into the cheek.
   On the forehead, cheek and lower lid, compare the mean absolute
   difference between display luma and its 6 px Gaussian blur. Keep
   each patch within 25% of the target in the denoised render.
   Then use `--views front three --width 1764` and compare the same
   fractions of each frame side by side with the close-ups.
5. Compare `shade` with `angle` from the same camera. The first has a
   soft key at camera left and warm bounce from the ground. The second
   uses the daylight studio. Keep one skin material for these views and
   `landing`. The boy starts with Dad's base colour, multiplied by
   (1.01, 0.93, 0.98) in linear RGB before the local marks and lips.

## Checks for every face

- **Reopen the dressed game file.** Compare the front, three-quarter and
  side views with the drawing in the same soft light. Check heads at
  400 pixels and again at 65 pixels. For the boy, measure vertically
  through each pupil. The upper lid sits about a quarter of an iris
  width above its centre and the lower lid about half a width below.
  Both the stand and the walk use the same open rest shape. Check the
  full blink and the laugh whenever its opening changes.
- **Check the light under the lids.** At rest Mum's upper lid covers
  15–20% of the iris, the lower lid touches its base and the inner brows
  relax apart. Move the lashes with the lids. Subtract the resting blink
  from the remaining travel so a full blink still seals. In the eye's
  occlusion texture, red carries a smooth fall in sky visibility toward
  the upper lid (1 to 0.22 on Mum). The same ramp's alpha shades the
  reflection. Check the extremes of vertical gaze, since the ramp turns
  with the eye.
  Match camera and pose in Cycles and the compressed game file in low
  sun and open shade. At a 400 px head, divide mean display luma in a
  6 × 4 px patch of each half of the white by an 18 × 18 px cheek patch
  below. Exclude the iris and glint. Compare at 130 and 65 px too.
- **Check the skin after baking.** In the game's complexion pass, call
  [`skin_detail.grain`](../art/blender/people/skin_detail.py) with rest
  positions in metres, linear colour, height in millimetres and roughness.
  Its `strength` can be a number or a mask. Start at one on smooth areas.
  Reduce it where the projection already carries pores, and fade it at
  the lips. The same cells break the shine and dent the surface. Look
  across the forehead and chin in low sun, then in soft light at 400 px.
  If the pores read as dirt in the shadows, reduce the pigment first.
- **Start at the front at full size.** Check the neutral face and the
  laugh side by side. The iris should never have white both above and
  below it. Avoid wide eyes with a round mouth. In side light, look for
  two folds from the nose when the cheeks rise. Reject a dark or raised
  ring around the mouth.
- **Match each expression that has a target.** Mark the same visible
  points on target and render at the same crop and resolution. Include
  both lids and corners of each eye, nose tip and wings, both corners of
  the mouth, three points on the upper lip border, inner edges, lower
  lip, teeth and gum, cheek fold, cheek outline, both jaws and chin.
  Overlay both sets on each picture. Average the straight-line distances
  and divide by the target's hairline-to-chin height. Aim for under 2%.
  Record the worst misses too. The corners in the picture set the width
  of the laugh. A nose-width ratio does not.
- **Measure lip colour against adjacent skin.** Sample upper lip and
  skin above it, then lower lip and chin, under the same light. Compare
  the ratios of display luma and blue to green with the target, within
  five percentage points. Keep saturation at or below the reference.
  The boy's laughing target has lower lip luma 103 beside chin 84 and
  blue to green of 0.91 beside 0.69. The upper lip is darker than the
  skin above it. Keep a visible bow, thickness and a soft texture change
  at the border without painting an outline.
- **Keep enamel in the lip's shadow.** The brightest tooth stays below
  the skin highlights. In shade the teeth darken with the rest of the
  face. Check for light leaking in at the corners, even on one tooth.
  Use the scene lights, with no emission or separate light on the teeth.
- **Keep form in shade.** At the front camera compare neutral and laugh
  in daylight and the low Landing sun. Keep the forehead and cheeks
  visible in soft light and retain red-brown warmth through the shadows.

### The light for heads

[head_light.py](../art/blender/people/head_light.py) holds the one
definition of the sun and the open shade that heads are judged in. The
Cycles script imports `sky` from it. A viewer in another language copies
`sky` and names this file beside the copy. Neither is in this repository
yet, so a thread that has its own copies must bring them up to date.

In open shade the sky shows on one side only. Until 31 December 2026
nothing came back from the ground or from the wall on the closed side. A
plain ball was 7.3 times darker there than on the open side, and the hair
on that side of every head was black. `BOUNCE` is the share of the open
horizon that comes back, in the colour of earth. At 0.12:

| Plain ball in open shade | Before | Now |
| --- | --- | --- |
| Open side over closed side, in the light itself | 7.3 | 2.8 |
| The same, read from the engine's picture | 7.4 | 2.2 |
| Change on the open side | | +0.5% |
| Change from the front | | +4.3% |

Sunlight does not change, and neither does the open side of a head in
shade, so older pictures still compare there. A bounce of 0 gives the old
light. Do not compare the closed side across the change.

When hair or skin looks too dark, draw a plain grey ball beside it in the
same light before you change a colour. Run this after any change:

```sh
python art/blender/people/test_head_light.py
```

### Dense checks across views

Use [face_match.py](../art/blender/people/face_match.py) outside Blender
with Python 3.12, MediaPipe 0.10.33, NumPy, Pillow and SciPy. Download
the unmodified `face_landmarker.task` from the `mediapipe-face-landmarker`
entry in the [catalogue](../assets/catalog.toml). The script checks its
hash and reads images locally. The game does not load the detector.

Trace both masks at render resolution as single-channel PNGs. Use value
1 for background or hair, 2 for face and 3 for neck. Use 0 where an edge
is hidden or has no counterpart, such as the hairline in bald clay.
Include the jaw against the neck. Keep the target mask fixed across runs.

```sh
python art/blender/people/face_match.py face_landmarker.task \
  target_04-boy-turnaround.png cycles_front.png \
  target_mask.png cycles_mask.png front.npz --crop 0 99 418 501
```

The mean covers all 478 points, divided by the target's vertical span
from forehead (10) to chin (152). Use that same denominator for the worst
distance between mask edges, checked in both directions. Aim for a mean
below 1.5% and no face or neck edge over 3%. Compare against the previous
render of the same view. Check the masks at the reported worst pixels.

For the fit, load the NPZ for each camera. The `features`, `face` and
`neck` arrays each pair render pixels with target pixels. The feature
set excludes the estimated oval. Pass all views together to `solve`
with the projected change of each pixel per unit of each sculpt or
camera control. Penalise large changes, particularly depth. Render and
measure again after fitting. Keep the separate eye and bite checks.

### Checking a full profile

Use the warm neutral guides created by the [projection step](#projecting-skin-from-an-invented-turnaround).
The profile mode runs without a detector. In a copy of
[Dad's trace](../art/blender/people/dad_fit.toml), set the crop dimensions,
the direction he faces and the forehead-to-chin height in pixels at this
scale. Trace each visible arc of the target as a sequence of increasing
image rows and x positions, measured from the top left. Keep gaps where a
moustache or beard obscures the skin. Freeze the trace before fitting.

```sh
people=art/blender/people
guide=out/art/dad-real/projection
python "$people/face_match.py" profile "$people/dad_fit.toml" "$guide/cycles_side_guide.png"
python "$people/face_match.py" turnaround "$people/dad_fit.toml" "$guide"
```

The first command compares each arc against the outer edge of the
registration material on its neutral background. It reports both the
render and reference coordinates at the largest miss. The second also
reads the first 478 pairs in each dense warp and the visible face and neck
edges from the front and three-quarter crops. A hidden right boundary
uses `-1` for the entire span. Both modes measure nearest points in both
directions. Do not use a finished portrait for this check. Hair changes the
silhouette. Inspect raking clay separately for sunken cheeks, a flat chin
or a pointed lip, even when the measurements pass.

### Repeating the boy's laugh check

Crop the laughing target to 516 × 619 at (405, 0) and resize it to
478 × 573. These are the 29 reference marks in that crop, measured from
the top left. Near and far refer to the camera. Keep the target marks
fixed and re-mark each new render. Soft borders and the gum between
teeth are estimates.

| Feature | Target pixels (x, y) |
| --- | --- |
| Near eye, outer, upper, inner, lower | (249,325) (294,309) (322,322) (294,323) |
| Far eye, inner, upper, outer, lower | (381,311) (418,291) (439,297) (413,302) |
| Nose, near wing, tip, base, nostril | (323,379) (397,369) (373,396) (350,390) |
| Near and far mouth corners | (293,445) (408,421) |
| Upper lip from near to far | (329,429) (364,422) (391,413) |
| Upper inner, lower inner and lower outer lip | (366,434) (366,472) (362,490) |
| Central and lateral incisor edges | (365,450) (344,447) |
| Gum at central and lateral incisors | (366,437) (343,438) |
| Far cheek, far jaw, chin, near jaw, near fold end | (451,373) (420,475) (364,546) (207,488) (283,452) |

Here the hairline is at y = 112 and the chin at 546. In the first
one-view fit the mean miss was 4.25 px over 434 px (0.98%). A raised
ring around the mouth was still visible from the front. Always inspect
the other views before accepting a low number.

The first two-camera fit reached 3.06 px (0.71%) yet left the upper lip
too thick and the teeth separate in front. After fitting the front lip
loops and the biting edge, the angled view gave 3.57 px (0.82%). Hold
the two views side by side. On the 478 px front crop the centre of the
upper lip spans about 14 px, down from 22 px, and the central incisors
end near y = 402. The mesh keeps 24 separate teeth, with 2,948 vertices
before subdivision. The inner corners are 36.47 mm apart at rest and
51.76 mm apart in the full laugh.

In the 478 px mouth crop, sample corresponding areas as the contour moves.
The final upper lip and skin above gave median display luma 41.1 and
71.1 (ratio 0.58, reference 0.55). The lower lip and chin gave 68.6 and
51.9 (1.32, reference 1.32). Blue to green was 0.735 and 0.896 for the
upper and lower lip, against 0.711 and 0.899 in the reference.

## Exporting expressions

The engine processes every vertex of a mesh for each active shape.
Split the head from the body after computing the smooth normals. Keep
the same skeleton, weights and normals on both sides of the seam. Hide
the split under the cord or the cloth and check it with the neck turned.

Keep expression shapes on the head, including the teeth, lashes, brows
and any moving eye surfaces. The body, hands and clothes carry none.
Use sparse position targets and omit displacements shorter than 0.05 mm.
Turn the eyes with `eye_l` and `eye_r` where present. Inspect the exported
meshes and check that a smile leaves the seam closed throughout the walk.
The Cycles [lid shadow](../art/blender/people/eyes.py) uses the distance
from the upper margin divided by the opening at the same horizontal
position. The exported eye has one wet surface with IOR 1.376, roughness
0.04 and no second coat. The lid shades the iris as well as the white.
Sample the same ramp on UV1 for ambient visibility (red) and specular
weight (alpha). Check both eyes under soft light and low sun after
reopening the GLB. The dark iris should retain a clear glint. Give
the teeth and mouth interior occlusion maps too. Check that the
closed seam stays dark when the head turns into the sun.

The teeth get almost no sky when the lips meet. Baking that pose
leaves a black opening when the jaw drops. In `game.mouth_shadows`,
sample the reduced face, gums, tongue and teeth together at half
laugh. Supply `LAUGH_WEIGHTS` on the profile for a fitted expression.
Allow at least 35% sky visibility on the incisors, rising to 55% on
enamel facing out through the opening. Fade the cap to 6% at the
molars, 12 mm behind the front edge. Leave the tongue, lining and
gums at their measured visibility. Compare the exported smile at
43% and 100% under the same sky and sun in both renderers. The glTF
importer in Blender leaves the occlusion map disconnected from the
surface, so a Cycles picture alone can miss black teeth in the game.

## Tie a rectangle of cloth

Start with the [flat pattern](../art/blender/people/cloth.py). Work in metres
in the bind pose, with a smooth closed collision form under the garment.
Keep the legs intact for the first standing and walking checks. The boy
always wears his shoulder wrapper in those checks.

1. Give `cloth.Pattern` a name, the **uncut** width and height, the two
   callbacks below and a grid spacing. Start at 20 mm for a rough fit.
   Use 10–15 mm for the folds. The cotton weighs 200 g/m².
2. `place(u, v)` returns an array of XYZ points, one for each grid point.
   Both inputs have shape `(rows, columns)`. The left edge is at `u=0`,
   the upper selvedge at `v=0`. Place the layers in their winding order
   with space between them. Include the turn of a folded edge here.
3. `tie(u, v, xyz)` returns the tied positions and one pin weight per
   point. Gather or tuck the corners before releasing the rest. Use 1 for
   held points, ease through the fold and use 0 for the free panel.
4. For an ordinary wrap call `cloth.settle(scene, collision, material, pattern)`.
   Blender measures the springs on the flat cloth, places it, draws in
   the pins and releases the guides. It returns the mesh with the flat
   UVs intact. Check winding, settle time and movement before cutting
   the hem. Compare the front, side and back with the turnaround.
   Look again at both foot strikes and both passing poses.

**The boy** uses an [86.8 × 72.4 cm pattern](../art/blender/people/boy_drape.py).
Start at his left shoulder, cross the back, pass under the right arm and
bring the outside edge back to his left. Turn the bands by 30° and gather
about 19 cm at each end. His shoulder needs a separate position solve
with a sliding overlap, friction against the arm and a 4% take-up along
the top. After at least 2.5 seconds the fastest point must move less than
1 mm/s. Split the grid around the gathered corners, turn in the upper
edge and cut the hem level across the weave. Preserve the interpolated
UVs through the cut so the loose warp ends keep their dye.

After the pleats, take in the front corners below the thumbs. Carry
that change down to the hem over 16 cm, taking in 1 cm on the right
and almost 2 cm on the wider left lap. Leave the shoulder and knot
alone. A hand may rest against the fabric. Check the depth of contact
on the dressed skin and inspect the fingertips in the picture. Keep
the captured arm swing.

**A waist wrap like Dad’s** uses the same pattern contract. For his
154 × 77 cm cut, wind the ends across the front, leave the outside edge
at his left hip and reduce the overlap towards his feet. Turn the top
3 cm down on the outside. Cast rays from the centre to find the waist
under the gathers, pin the first 43 mm and taper to zero by 83 mm. Use
10 mm spacing and 0.045 bending stiffness.

## Dressed exports

Build the neutral portrait and its projection first. Use the same art
directory for the people study, motion study, targets and portrait.
Build the [child motion library](motion.md) before exporting the boy.
The exporter reads `out/motion/child.glb` next to `out/art` by default.
For the 29-clip reference build, pass
`--motion out/motion/ready/child_6.glb`. Keep
the clip’s heel and ball labels. The boy uses the motion study for the
64-joint skeleton only. His `Walk` comes from the child library and retains
its key times and travel. The scaled armature needs the pelvis track
divided by the armature scale exactly once.

Level zero writes the full joint library as `boy_clips.glb` beside the actor.
Only `run` and `set_off` get an extra weights track at this step.
Use the same four named controls on the shoulder wrapper at every
level. Add them after reduction so the warp ends follow the woven hem.
As the heel rises under the knee, the back panel rolls up over the
calf. The other pair of shapes opens the edge over a trailing foot.
The driver reads both ankles in the pelvis's bind axes.

Once all four levels are in the proof directory, fit the rest of the
wrapper in one pass. Give it the original joint library, before any cloth
tracks were added. The last directory receives four dressed actors, their
inspection reports and one shared `boy_clips.glb`. Use that set together.

```sh
timeout 360 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/boy_lap.py -- out/art/boy-real/proof \
  out/motion/ready/child_6.glb out/art/boy-real/fitted
```

The first four weights keep the travel motion. The next four fold the
back above the heels and clear the hands in `pick_up` and `put_down`.
Knee flexion and the distance from wrist to knee drive the fold. Both
ankles rise towards the pelvis when he sits. That brings in the lap,
followed by the pressure of the seat and a tuck as the hands cross the
knees. The last control gives the left thumb room in `idle_look`.
The controls add together on one wrapper track. After fitting, bake
normal deltas for every cloth shape on the final triangles of each
level. The face and hair keep their original targets.

The seam is on the boy's left. Lay the front across both knees in the
recorded `sit` pose and run `cloth.settle_pose` against both hands once.
Transfer the result through each level's own skin weights. Fit the
underside to a flat seat 30 cm across and 30 cm high. Keep the loose
ends in the same folds as the woven edge. The shoulder and finger
adjustments are timed to this take. When replacing it, check the
crossings again and remove any corrections already in the new motion.
The right hand stays on its recorded path at the `passes` label.

Use the same level-zero UV mask for all four scalp bakes. The colour
under the coils is the dark root pigment with roughness 0.90. Fade
back into skin over 9 mm, keeping the ears out of the painted area.
Check the back of the head at 65 and 400 pixels under low side light.

Check the exported library with the dressed mesh. In Blender, load
the clips with `clip_proof.load(..., scaled=True)` and switch with
`clip_proof.select_clip(scene, arm, name)`. Check that the hem drops
back to rest when switching from run to walk. Sample the original
keys and the intervening motion at 60 Hz. Check the woven fabric
separately from the loose ends, and look from behind as well as the
side. For every character, keep L0 and L1 skin penetration within 5 mm
with none visible, and at L2 and L3 keep everyone covered with no skin
showing through the cloth over more than one pixel at 1080p and the
game's field of view from 6 m and 20 m respectively. Inspect the lap from 40 cm
above the ground, then test the halfway blends in both directions with
`idle`, `walk` and `run`. Crouching still needs its own fit.

Choose a separate output directory when the engine has a file open.
Repeat the boy command with `--level 1`, `--level 2` and `--level 3`
to check the same folds and motion at all four distances.

```sh
timeout 600 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/boy.py -- out/art --stage export --level 0 --size 2048 \
  --motion out/motion/ready/child_6.glb --output out/art/boy-real/proof
timeout 600 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/dad.py -- out/art --stage walk --size 2048 \
  --output out/art/dad-real/proof
```

Each profile supplies the neck blend, eye fixation, sole contacts, enamel,
skin bake inputs and clip names. Keep the costume and the pose in the
character's entry point. Give `game.build` the dressed meshes and the
offset of the body in the source index table. The boy uses the same
64 joints as Dad. His `Walk` contains two steps and retains the distance
travelled. Reimport the file, check the first and last poses, and measure
heel and ball motion in world space over each flat contact.

For each pose family, `COVERED` gives the half-width and the lower and
upper heights of a band in bind space, in metres. Cut only where the cloth
covers skin throughout **every** clip. Leave about 30 mm inside the edges.
Omit a family to keep the skin until new poses have been checked.
Inspect the silhouette as well as testing intersections. A disconnected
piece entirely outside a wrap can pass the crossing test. The exporter
rejects isolated skin in the band before reducing the mesh.

Count the primitives in the GLB, including every material on a mesh.
The report's `draws` includes props. The nail plates share the body atlas
and retain their last finger joint. At level one the mouth shares the
face atlas and the two eyes share a draw. Eye bones steer the globes.
Only the face carries `eyeLook*` shapes. Pupil dilation at level zero
belongs to the eyes. The audit counts moving shapes across the whole
character and rejects empty targets on individual meshes.

Check the back of each hand at rest and with the fingers open. Measure
from the wrist joint to the middle knuckle, then follow the joints to
the fingertip. On the boy those distances are about 57 and 66 mm. End
the forearm adjustment at the wrist. If it continues onto the palm the
skin hides the knuckles and makes the fingers look short. Keep the
thumb forward and the little finger more bent than the index in `Stand`.

For the boy's game maps, `boy_game.complexion` runs after the portrait
projection. Where the camera grazes the jaw, replace the stretched
texels with the outer cheek tone and fine relief in rest space. Keep
small changes in skin colour below the contrast of the broad patches
on the arms. Check the result under low side light as well as in shade.

## Short coils in the game

For close portraits, keep the individual curves. For the game,
[coils.py](../art/blender/people/coils.py) projects the same groups of
springs into a tile. The lower part of the atlas repeats across the head.
The remaining rows hold individual curls, lashes and brow hairs.

Start with the joined neutral mesh after `skin.masks`. Adjust the
`scalp` point attribute for the character's hairline. On an unsubdivided
mesh with the portrait skin material, update the view layer and call
`coils.undercoat(o, L, beard=profile.BEARD)` before baking. This adds colour,
roughness and relief to the skin below the curls. After growing the brow
and lash curves, call `coils.build(o, L, out, level, beard=profile.BEARD)`.
Attach the returned mesh to the head. Exclude the source curves from export.
Pass `batch=True` for a dressed export. This scales each layer's vertex
alpha by the common cutoff divided by its own cutoff, preserving coverage
with one material. Keep the original lighting directions when separating
moving facial fibres from the rigid crown.

The default near, middle and distant grooms have eight, four and two shells.
Only the first two have separate cards at the edges. The shells share one
1024-square colour and coverage map and one normal map. Export active vertex
colours with `export_vertex_color="ACTIVE"`. In glTF the material multiplies
the texture by `COLOR_0` before the alpha test. Its RGB channels shade each
layer and its alpha fades the roots along the hairline and cheeks. Inspect
the reimported GLB under a broad light and against a low sun. Check for
holes in the crown, solid brows and visible corners on the cards.

For the boy, use `boy_game.curls` to taper the hair at the forehead and
around the ears. Pass `pigment` to `coils.build` to keep the colour
independent of the density map. Brightening the thickest clumps makes
grey streaks in broad light. Give `coils.undercoat` the same `inner_brow`
as the groom. Pass the `tufts` module to both calls. The ground is a
69 mm repeat of the portrait locks seen from above. Bake the same hooks
into the root shadow on the skin. The textured layer uses the height of
each lock for its normal and the occlusion in the hollows. At the two
nearest levels a darker repeat of these curls under the tips keeps the
sky out of the crown. Break up its edge and fade its height and coverage
about 25 mm behind the hairline and above the ear. Leave the hooks
visible against skin at the temples.
Check the silhouette against the Landing sky in both renderers. At
400 px head height, look for sky more than 8 px inside the outline.

[tufts.py](../art/blender/people/tufts.py)
projects sixteen pairs of portrait coils from the side into
the strip used for beard tips on other faces. Check the holes in the loops
on the alpha map. The shading runs from root to tip and the normal map
follows each strand. The crossed cards share the scalp normal, with a
small turn towards each plane. At level zero, 2,250 pairs stand about 4 mm
above two darker layers. The same curls taper to 2 mm at the temples. At
level one, use half the pairs, slightly wider. At levels two and three,
keep one layer with denser vertex alpha over the crown. Splitting the
same face budget in two leaves a visibly angular outline. Only level
two still has separate tips. Check the
side view against the sky for rows of horizontal strokes. Check for
visible scalp from behind and above at levels one and two.

After fitting the cloth, run the crown pass on the dressed actors before
packing any textures. Keep each actor with its original clip library.

```sh
timeout 120 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/crown.py -- out/art/crowns \
  out/art/boy-real/fitted/boy_L?.glb out/art/dad-ready/dad_L?.glb
```

The loose cards stand above the denser layers. In open shade, too much
sky on each card shows up as isolated grey hooks. Compare the same GLB
in Cycles and the engine with local exposure off. Check the nape and
temples against a low sun, then turn to face the light and check that
the curls still show. Repeat at head heights of 400 and 65 pixels.

The second UV set puts a card on a short visibility ramp. Only the
outer bend reaches full sky. The middle row keeps the shell's original
visibility, including Dad's weaker occlusion. A lighter specular weight
on the crown keeps a narrow sunlit rim. Where the face shares the hair
material, keep the original on the moving brows, lashes and beard.
On Dad, narrow the opaque outline of the loose curls by multiplying
their vertex alpha by 0.33. Keep the dense layers and the boy's mask
unchanged.

Finish the dressed PNG exports in fresh directories. Mum skips the crown
pass and goes straight from her fitted export to `cotton.py`.

```sh
timeout 120 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/cotton.py -- out/art/cotton \
  out/art/crowns/boy_L?.glb out/art/crowns/dad_L?.glb
timeout 360 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/cloth_normals.py -- --scaled \
  out/art/boy-real/fitted/boy_clips.glb out/art/final out/art/cotton/boy_L?.glb
```

Check the shoulder knot from behind. The outer turn catches the light,
while the crease below stays dark. The cotton pass checks closed pieces
for reversed winding, repairs the knot on earlier exports and bakes its
sky visibility again. It adds a dyed sheen and keeps Dad's existing maps.
Check the weave in low sun and open shade, close up and at three metres.

When cloth controls overlap, run the second command with the complete
library for that body. Omit `--scaled` for adults. The fit samples each
keyed combination after skinning and solves for the normal deltas in
the rest frame. Each clip has a baseline weight plus the distance its
controls travel, so a long seated hold leaves room for the folds on
the way down. At zero weight the base normals remain exact. A linear
fit can still miss tight folds. Compare side and rear views of the hem
against Cycles through `pick_up`, `put_down`, `sit_down`, `sit` and
`get_up`. Repeat the fit when the library changes.

Pack the game copy with [`gpu_textures.py`](../art/gpu_textures.py).
On the boy, `extras.maxSide` selects the first whole mip that fits
the budget. The skin atlas is 1024 pixels at level one and 512 at
levels two and three. Drop the weave normal at those last two levels.
Check both sides of the switches at 2, 6 and 20 metres.

The short hooks and the long ones use different rows of the fibre atlas.
Their vertex opacity halves on the short row, so its texture needs twice
the alpha to pass the same cutoff. The image's `extras.alphaTiles` records
the left and top in PNG pixels, side length and effective cutoff of each
square. The packer preserves the covered fraction separately in each mip
while whole squares still fit, down to three texels per hook pair. It
leaves the ground, brows and lashes at their filtered values. Check the
decoded GPU blocks at six and three texels as well as the PNG in Blender.

To customise the cut, pass the same growth fields to both operations.

```python
surface = strands.surface(o)
coverage = None
if profile.BEARD:
    coverage = beard.project(o.data, surface[0], L, out / "projection", target,
                             shape=getattr(profile, "shape_beard", None))
growth = coils.groom(surface, L, beard=profile.BEARD, beard_density=coverage)
coils.undercoat(o, L, beard=profile.BEARD, growth=growth)
# Bake the skin and grow the brow and lash curves on the same mesh.
hair = coils.build(o, L, out, level, beard=profile.BEARD, growth=growth)
```

`groom` accepts two optional arrays with one entry per neutral vertex.
`density` multiplies coverage from zero to one. `length` sets the length
in metres. Supply `edge(points, landmarks)` to draw a different hairline.
Return signed distances in metres, positive where the hair grows.
For a beard, use the registration files from the skin projection.
Pass the turnaround PNG as `target`. The fraction of dark pixels in
7 × 7 windows (about 3 mm on Dad) sets beard coverage and lengths
from 2 to 8 mm. The rays facing each cheek carry the most weight.
The opposite cheek supplies points that no camera sees well.

Compare the visible result with `beard.compare(profile, out, target, label)`
in Blender. It reads `cycles_<label>_{front,three,side}.png` at the
turnaround framing. The same windows and colour test apply to both
pictures. Each point inside `BEARD_REGIONS` counts once, including
bare patches. Aim for a mean absolute difference under 10 percentage
points in each view.

When the face fills the frame, pass `close=True` at level zero. This
keeps more of the smooth root surface, adds small rings at different
depths and follows each brow and lash curve with a tapered ribbon.
Reserve 60,000 triangles for this separate groom. Ordinary level zero
stays below 15,000 triangles including brows, lashes and beard.

The hair takes its normals from the curved scalp and jaw. Keep custom
normals and both UV sets when exporting. The first addresses the shared
curl atlas. The second reads a linear 32 × 4 visibility ramp, with a
low value near each root. It feeds glTF occlusion, leaving direct light
independent. Check that every hair primitive has `TEXCOORD_1` and its
material sets `occlusionTexture.texCoord` to one.

## Etebom's portrait and hands

Use `target_etebom_turnaround.png` (1983 × 793) for [Etebom’s
shape](../art/blender/people/etebom.py) and groom. The seated portrait
guides his expression. The front drawing turns about five degrees. Fit
that turn in the camera and keep the neutral ICT skin symmetric. Fit all
three views together, including the profile outline and the [span
constraints](../art/blender/people/etebom_fit.toml). The identity penalty
limits changes in depth. Apply the soft tissue forms after the fit and
keep expressions in the face shapes.

The clay check writes five views and `registration.json` under
`out/art/etebom-real/clay/`. Compare each of the first three views
with the corresponding crop at half opacity. Check the lips, nostrils
and ear roots from below. Report offsets in millimetres at eye depth,
positive right and down. Treat the chin under the beard as an estimate.
Compare the surface spans with the adult male 5th–95th percentiles
in [FAA HF-STD-001B, exhibit 5.12.3.2.1, item 14](https://hf.tc.faa.gov/publications/2016-12-human-factors-design-standard/full_text.pdf#page=542)
for crown to chin and [ISO/TS 16976-2, table 3](https://cdn.standards.iteh.ai/samples/67529/0f95cb22b6b546fdbff01d48a569ba2b/ISO-TS-16976-2-2015.pdf#page=10)
for the other spans. These population samples provide a scale check.

```sh
timeout 210 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/elder_clay.py -- out/art clay --views front three side low boy

timeout 620 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/elder.py -- out/art --size 2048 --label portrait
```

This writes `etebom_L0.glb` and `etebom_hands.glb` to
`out/art/etebom-real/portrait/` alongside their notices. These are
isolated studies before dressing and rigging. Set `--size 1024` for
trials. Creases follow the neutral mesh through the normal bake. Fit
the nails after shaping the joints. Narrow fingers towards their bones
so that the two sides of a web cannot fold past each other.

[silver.py](../art/blender/people/silver.py) builds his hair, because
grey hair shows its shape by the shade between curls and not by its
outline alone. From across a table his coils are not fibres. They are
rounded clumps 8 to 15 mm across, pale on top, with shade between them.
So each clump is a solid, lumpy dome
([clumps.py](../art/blender/people/clumps.py)) that carries a picture of
coils, and a low bed between the domes is the shade. Cards are only for
hair that is loose: sprays that stand 7 mm (`HALO`) past the domes, out
to the outline, and single curls along the edge. The body of his beard
is built the same way, and its domes are bound to the skin under them so
that a smile carries them. White, grey and dark strands keep their own
colour in the picture. The tint on each vertex only shades them. Hair
that faces the sky gives up some blue, or the crown turns blue in open
shade. From the far temple you look under the front of the bed, so a
lining closes it there.

A coat made only of cards showed curls in Cycles and grey speckle in the
engine: the coils were finer than the engine can hold at 400 pixels a
head. Judge his hair in the engine at 400 and at 130 pixels, beside the
drawing, and not in Cycles. What the solid clumps taught:

- **Matching tones is not enough.** Measure the 10th, 50th and 90th
  percentile of the hair's brightness against the drawing's. The first
  domes met all three and were pale dots on a dark cap. The drawing's
  contrast is at 3 to 5 mm, the size of one curl, and from clump to clump
  it changes only a little. So the contrast belongs in the picture of
  coils, and the domes and the bed stay close in tone.
- **The engine already shades the gaps.** Darken the foot of a dome a
  little and no more.
- **Keep the solid mass under the loose hair.** Domes that reached the
  traced outline pushed it out by 4 mm. Their tops stop 7 mm short of it.
- **A dome takes its picture from inside the body's tile.** A material
  that is not cut out cannot share the sheet with one that is, so the
  domes use the same cut-out material as the cards, at full cover.

Pictures of him made before the light had a bounce show the far side of
his head near black, in Cycles as in the engine. That was the light, not
his hair. See [the light for heads](#the-light-for-heads).

His hairline and the outline of his hair are traced from the drawing.
`SCALP_EDGE` in `etebom.py` is the hairline on a flat map of the crown,
and `SCALP_THIN` is the width of the thin band inside it at each corner.
`scalp_loft` is how far the hair stands off the skull, read from the
outline in the front and profile views. The three-quarter view draws
his head about 10 mm further back than the other two, so its outline
cannot be met.

The sprays stand on the domes and reach the outline, and each is at
least 6.5 mm long however short the hair. When the hair looks wrong,
build it with each part in its own colour and see which part you are
looking at. Along the edge, loose curls lie on the skin. A third of them
stand, so the edge still shows where you look along the scalp.

His age is in the clay and the normal map, not in colour.
[etebom_creases.toml](../art/blender/people/etebom_creases.toml) holds
the creases traced on the front of the drawing, in millimetres from the
eyes. `age_lines.relief` stamps them and `etebom.contour` presses the
deep ones into the clay. The stamp reaches only the front of the head.
The folds down the side of the neck are a pattern in `age_lines.skin`,
and the long neck muscle is in `relax_collar`. A crease fades towards
both ends of its trace. Trace a long line as one path and carry it past
the drawn ends: two paths end to end leave a gap where they meet, and
the line looks half as long as it was drawn.

His face at rest is mild. `REST` lifts the inner ends of his brows by a
fifth of their travel. The fold above his lid is shallow (`LID_RELIEF`)
and the roll that hangs over the outer lid in `contour` is light: a
heavy one shades the whole socket, and a mild man looks stern. Measure
the opening of his eyes at the lid landmarks, in the head's own space,
against the same landmarks cast from the drawing on to the head. His
head is tipped in the drawing, so heights read off the front picture
are short. His brows are broad grey hairs: at 400 pixels a brow is a
soft bar, and thin hairs far apart in tone are a few white scratches.

He smiles with closed lips, and his teeth show only in speech.
`etebom.POSES` holds his own smile, surprise, anger and grief. Play
those on him before the shared table in `expression.py`. The shared
anger opens the eyes, which on him is only alert, and the shared grief
is mostly a lift of the inner brow, which his rest already has a little
of. Put rest, anger and grief side by side at 400 pixels and check that
each can be named. `TOOTH_WIDTH` closes the gaps between his teeth,
which read as a jagged dark row at 800 pixels. He has a tongue, as
every head does unless its profile sets `TONGUE` to false: without one
an open mouth is a black space behind the teeth.

The three mip rules in `alphaTiles`, `alphaRidge` and the sheet's own
contrast keep the curls as lines at a distance. Without them they join
into flat plates. Both must appear in the extras of the `Fibre density`
image in the exported file. Bind both halves of a beard tuft at the same point on
the neutral face, so a smile carries the entire curl. The lids rest
8% closed (`BLINK`) on top of the fit, and `blink_travel` gives that part
back so a blink still shuts. Check the seam of the lips at 800 pixels: a gap of half a
millimetre shows the teeth.

```sh
blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/test_silver.py
```

Judge the hair with the smoothing over time that the game uses. Four
samples in one frame make single hairs look broken.

Use the head for the skin packing step below with `--ear-x 0.073`.
In both Cycles and the engine aim at (0, 1.610, 0.051) metres in glTF
coordinates from 1.6 m away. Turn the camera −34° about Y and frame
26 cm at 400, 130 and 65 pixels. Keep the same crop in open shade,
direct sun and backlight. At 130 and 65 pixels, step the camera from
−30° to −38° in two-degree increments. Inspect the beard and crown for
flashes between adjacent frames at the original resolution.

## Nkoyo's clay

Nkoyo is an old woman. Her drawing gives three views, but her first fit came out as a man of 60. Two mistakes caused most of it:

- **The marks were wrong.** In the three-quarter view, the nose tip was marked on the far nostril and the mouth corners were 20 pixels off, up to 9 mm on her face.
- **The angles were assumed.** The fit took the views as 37° and 90°. She is drawn at about 28° and 78°: her far lashes still show in the "profile".

A fit cannot say that a mark is wrong. It makes up the difference with a heavier brow, leaner cheeks and a pressed mouth. Draw the marks over the picture and look at them before you change any weight.

`nkoyo_fit.toml` now holds her outlines as well as her marks, traced within 0.4 mm of the drawing's edge: jaw, chin, brow, nose, nostrils, lips and the visible opening of each lid. The build runs in this order:

1. `face.fit_profile` finds a younger face and the three cameras.
2. `refine.identity` moves that face towards the outlines, inside the range of real faces.
3. `refine.follow` bends what is left on to them.
4. `nkoyo.contour` ages her by hand: hooded lids, bags, the smile fold, fallen cheeks and full lips.
5. `refine.follow(again=True)` puts the aged face back on the outlines.

`bend` in the file sets how stiff step 3 is. At 3 the jaw goes lumpy, and at 8 the nose and the near jaw leave their outlines. She uses 5.

### Soft lines inside the outlines

The outlines place her bones. With those right she still read as stern, because of what lies inside them: lids, lips and folds. Those are traced too, in `[[soft.line]]` entries of the fit file, and three more steps follow the five above:

6. `soft.fit` puts a row of the mesh on each traced line in the front and three-quarter views. A row is an edge loop, the ring so many faces outside a loop, or a list of marks. Each vertex makes the smallest move that satisfies the views that show it, and the move fades within a few millimetres, so the outlines keep what they placed.
7. `nkoyo.edges` builds the crisp forms that hang from those rows: the skin that rests on each lid, the rim of the lips and the full lower lip.
8. `soft.carry` takes the lining of the mouth and the eye sockets along with the skin. Left behind, it shows as a pale speck at each corner of the mouth.

What went wrong, so you can skip it:

- **Trace the lash line, not the fold.** Her upper lid has two dark lines close together. Tracing the upper one opened the eye by 2 mm and gave her a stare. The lid edge is where the eye begins, below the lashes.
- **Check each trace on a 12× crop with a grid** before you fit to it. A three-quarter lip edge drawn by eye was 4 mm high.
- **Depth costs most.** Two views drawn by hand disagree by a millimetre. At 26° that becomes 2 mm of depth, and the lips stand out like a beak. `STIFFNESS` in `soft.py` makes a move in depth eight times dearer than one across.
- **Count rows, not millimetres, for a fold.** The fourth row out from the lashes is fitted to the traced fold. `HOOD` then pushes the rows beyond it forward and slides them in over it. Because the form is tied to rows, it stays on the line wherever the fit puts it.
- **A relief on the lips moves her profile.** A fuller lower lip looked right from the front and stood 3 mm proud in profile. Check the side outline after every change to the mouth.
- **A cheek is a step, not a bump.** Her fullness runs right up to the smile fold and ends there. `nkoyo.contour` raises the cheek side of `SMILE_FOLD` within 5 mm of the line and lets it fall away slowly towards the ear.
- **Hide the nostrils by lowering their rims**, not by moving the whole base of the nose. Raise the sill behind each rim a little as well.

- **A fold drawn twice is two folds.** Her smile fold was in the clay and also among the traced creases, 3 mm apart, and read as two grooves. A soft fold belongs to the clay alone. A crease marked `single` in the file has no finer line beside it.
- **Tilt the lower lip, don't push it.** Fitted, it leaned: its top stood 1 mm in front of the profile and its rim 1 mm behind. `nkoyo.edges` sets the top back under the parting and swells the rim, and fills the skin under it. Measure the profile of the mouth against its outline at every 2 px.
- **Add what is uneven last, as shares of face shapes.** `UNEVEN` in `nkoyo.py` closes her left eye a little, raises her right brow and lifts the left of her smile, by 1 to 2 mm. `expression.displacement` takes the same share off that side's travel, so both lids still meet in a blink.

`nkoyo_creases.toml` holds 22 creases traced on the front view, as Etebom's file does. Its depths are at full strength. Her `FOLD_STRENGTH` of 0.38 scales them with the general folds.

`elder_clay.py` lights every clay the same way: one large soft light from the front and the viewer's right, slightly above, fixed to the head. Its clay is as dark as the drawing is in grey, and the eyes are painted so the lids can be read against them. Then judge it at 130 px beside the drawing in grey. Close the lids with the full blink before you paint her: they should meet within half a millimetre.

### Her braids, as mass first

Her hair is the largest form on her head, so its bulk is built and measured before any strand. [nkoyo_braids.py](../art/blender/people/nkoyo_braids.py) starts from three plain forms: a bed of pulled hair over the skull, a cornrow from each root to the bun, and the bun as a ball. `[hair.outline]` in the fit file is the outer edge of her hair traced in each view.

- **Fit the bun as a ball before placing it.** Guessed by eye it was 40 mm too small and too far forward. A least-squares fit of an ellipsoid to the traced edge in the profile and the front view put its middle 186 mm behind her eyes and 99 mm above them, behind the crown, 170 mm across.
- **Measure how far the hair stands off the skull.** Hers stands 19 mm off on top and at the sides. A cornrow alone is 8 mm high, so the rows lie in a bed 12 mm deep.
- **Trace the hairline on the skin, not on the silhouette.** In profile the loose hair at the forehead stands in front of the skin, and a line drawn there is 10 mm out.
- **The three-quarter drawing turns the bun about 10° further than her face.** The profile and the front view agree with each other, so the mass is held to those two.

The mass is within 2.4 mm of the outline in the front view and 2.8 mm in profile, on average. In the three-quarter view it is 13 mm out.

### Her skin and her braids in the game

```sh
timeout 1700 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/elder.py -- out/art --person nkoyo --size 2048 --label portrait
```

This writes `nkoyo_L0.glb` to `out/art/nkoyo-real/portrait/`. A profile with a `groom` function builds its own hair. Etebom has none, and takes `silver.build`.

Her hair is one mesh of about 25,000 triangles on one sheet of 1024 pixels:

- **Rows.** `[[hair.row]]` in the fit file traces eleven rows on her left side, four in the front view and seven in profile. Each is carried on over her head to the bun, and two more rise from the nape. Where two are more than 26 mm apart a third of the way along, another lies between them. Her right side mirrors the left, which makes 36. A row is a solid plait: `plait.lobes` puts the crossing of the three strands into a half tube of four sides, and the same plait is the picture on it. It is pressed to two thirds of its height, because a cornrow lies flat.
- **The hair under the rows.** `depth` says how far it stands off her skull: 2.5 mm where the rows begin, 13 mm over the top of her head and 18 mm where the bun sits on it, 15.5 mm at the sides behind her temples, 9 mm over her ears and 26 mm at the nape.
- **The bun** is eight braids wound round a ball and three laid across them. The ball under them carries a picture of more braids, in shade.
- **Partings.** A strip of combed hair lies between each row and the next, as silver as the rows beside it. It is open to the scalp for the first centimetre of a row and closed after that.
- **Loose hair** is in three layers: fine curls painted on the skin, a thin mat of curls 1 mm over them, and about 300 cards of one to three curls. Those at her hairline lie along the rows.
- **Brows** are 110 flat hairs each, over a faint dark band in the skin.

[nkoyo_strands.py](../art/blender/people/nkoyo_strands.py) renders the loose hair for the sheet from strands, and keeps a rank for every strand beside the picture. A strand's alpha is its rank, so a card that lets less of its picture through loses whole strands and never thins them all. `thinned(share)` gives the vertex alpha that shows that share of the strands.

Her skin takes its own colours in `nkoyo.complexion`: her cheeks, the two lips, her moles, the dark of her brows, the skin under her loose hair and the finest curls on it. `SKIN_TINT`, `EYE_STAIN` and the eye colours in `nkoyo.py` are read by the shared skin.

What went wrong, so you can skip it:

- **Fit the outline before anything on it.** Render her from the drawing's own camera and compare the two outlines line by line: the width at each height from the front, and the top line and the bun from the side. Where her rows begin they stood half as far again off the skull as the drawing has them, and over her ears 27 mm where it has 17. No change to a braid could make that a head of cornrows: it read as a hat. The bun was 7 mm too far forward as well.
- **Measure areas, then count what is pale.** A point sample of the bun said it was half as dark as drawn, and the mean of an area said it was right. The mean of her hairline was right too, while half of it was white curls: in the drawing a fiftieth of that skin is as pale as a hair, and the rest is her own brown at four tenths of the forehead's brightness. Counting the pale, the dark and the other pixels in fixed boxes found it.
- **Her silver is in locks.** White hairs spread hair by hair through a plait are the mean of the two colours at any distance, a paler brown. One white bundle of the three is a white lump every other lump along a side, which read as dashes. `plait.greying` gives each bundle twelve locks that wind round it, and a lock is mostly white or mostly dark, so it comes to the top as a pale thread a millimetre or two wide. The first of a row has 31%, 25% and 18% white in its three bundles. Count the pale and the dark pixels of a row against the drawing's, and take the white hair's own colour from the drawing's pale pixels: the mean alone was matched by a grey cap.
- **Give each row its own amount.** One row keeps its silver for longer than the next. The rows that begin at her temples go dark sooner, and those over her forehead keep it nearly to the bun: where they went dark half way up, the dark half read as more bun, and her crown looked a centimetre short from the front. The rows of her right side are not the mirror of her left in this.
- **A braid is open below.** It is a half tube, so the engine looked under its edge to the sky. Run the edges of the partings up inside the braids, seat the braids of the bun into the ball, and draw both faces of the sheet.
- **Rows far apart at the nape show the sky between them.** The hair there stands off her neck, and from the side the eye goes between two rows and out behind. Lay another row in.
- **Bands cut into different numbers of faces leave cracks** where they meet on one circle. Each band of the ball goes a little way under the next.
- **A braid that ends short of the seat leaves a pit.** Every braid of the bun runs on into the hair on her head.
- **A row is whole a centimetre from where it begins.** At full width from its first point it reads as a post. Thin for three centimetres it read as a peg, with the scalp open beside it, and her forehead looked a third taller.
- **Curls at the hairline lie down.** Standing, they made a roll a centimetre proud along it.
- **Paint what is finer than a pixel.** A strand on a card is 0.4 mm wide. At 400 pixels to a head the engine keeps a few specks of it, where Cycles shows a haze. The level lines of a noise are thin kinked loops, and painted on the skin they only go soft with distance. The same holds for a brow: flat hairs alone are a pencil line, so some of the dark is in the skin.
- **Keep a plain colour away from the others on the sheet.** Her brows take theirs from the middle of a strip 190 pixels wide. Ten pixels from a strip of silver, the small copies of the sheet mixed the two, and her brows went pale from across a room.
- **The skin under thin hair is skin.** A bed of dark neutral roots under her silver curls made a grey brim. It is her own brown, darkened.
- **Compare her colour with her family's, texture against texture.** Her forehead had more than twice as much green as blue where Dad, Mum and Etebom have 1.8 to 2.0 times, and she was orange in the sun.
- **A narrow eye takes less shadow from its lid.** `SCLERA_SHADOW` at Etebom's value left her no white at all. Dry her lips as well: glossy, they took the sky's colour in the shade and went mauve.
- **A positive yaw shows her left side**, the side the drawing shows, with her mole.

Frame her at (0, 1.665, −0.01) metres from 1.6 m away, in a square of 640 pixels at 400 pixels to a head and 208 at 130. Her bun stands 9 cm over her head and as far behind it, so a head's frame cuts it off. Turn the camera 0°, 25° and 76°.

## Pack skin for the engine

Keep the dressed L0 with its PNG textures. After GPU packing, take the
sealed folder for one person and that original L0. Use a fresh output
directory and put `ktx` on the path. The same command works for each
character exported with the shared Face, Eye l and Skin • atlas layout.

```sh
blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/skin_pack.py -- shipping/dad png/dad_L0.glb skin/dad --ear-x 0.080
blender -b -t 4 --factory-startup --python-exit-code 1 -P art/blender/people/test_skin_pack.py
```

Measure `--ear-x` in metres from the centre to where the ear leaves the
head. Start at 0.080 for Dad, 0.074 for the boy and 0.076 for Mum.
Compare the inner ear and the rim with Cycles in the same backlight.
Moving the root out keeps the rim thin while reducing light through the
inner ear. Check that the cheek, nostrils, lids and skull stay opaque.

[The packer](../art/blender/people/skin_pack.py) traces the ears once
on the dressed L0. Every level shares its UV layout. The linear BC7 map
stores effective thickness in green, up to 30 mm. The draft
`KHR_materials_scatter` uses the existing skin colour. The engine reads
thickness through the emissive slot, so keep it free. BC5 normals start
from the original PNG and use the same unit-vector mips at each level.
BC5 and BC7 occupy the same number of blocks. Include the extra R8
roughness texture from half resolution down when budgeting the engine.

The step verifies source checksums and compares the saved buffer views.
It copies the motion library, props and notices verbatim and writes
`SHA256SUMS` over the release. Keep packing logs outside the release.

## Projecting skin from an invented turnaround

Use the same three neutral crops and fitted cameras as the portrait.
The offline [face matcher](#dense-checks-across-views) needs its virtual
environment in `.venv` and its verified `face_landmarker.task` beside
that directory. Pass the folder containing both as `--matcher`.

```sh
timeout 720 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/people/skin_from_target.py -- out/art --person dad \
  --matcher out/art/boy-real/face_match

timeout 420 blender -b -t 4 --factory-startup --python-exit-code 1 \
  -P art/blender/person.py -- out/art --person dad --stage skin \
  --project-skin --views front --label projected --width 414 --samples 12
```

Re-run the first command after any sculpt, camera or target change.
It renders a neutral guide and a unit diffuse pass per view. The front and
three-quarter crops use 478 paired landmarks plus measured marks around
the ears. The side view uses the profile controls because the detector
needs more of the face. The maps and source-vertex UVs go to
`projection/skin.npz` in the character's output directory.

The skin shader takes a local colour ratio from the blurred target divided
by the blurred diffuse pass, along with a fine residual for bump and
roughness. It gives more weight to the most direct view. Unseen areas and
rejected features retain procedural skin. For a game bake, call
`skin_from_target.bind(o.data, L, out / "projection")` after `skin.masks`.
Pass the result as the third argument to `skin.skin`. Include the NPZ in
the bake cache key. Check the same mesh with the key light on the other
side. Look for a stationary highlight, a second nostril or a projecting
brow shadow. Keep the guide, matte and detector files out of the game.
