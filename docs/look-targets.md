# Ten frames to match

**The art lead accepted 01–09, including both expressions in 04 and both turnarounds. The owner has yet to confirm them.** These are generated pictures of fictional people. Nobody is modelled on a real person.

Open `targets-sheet.png` and `versus-sheet.png` beside `target_*.png` in the local `out/art/targets/` pack. The comparison uses earlier studies from different cameras. For the [two gates](art-direction.md#draw-the-target-then-match-it), lock camera and exposure. Compare 01 with Cycles, then Cycles with the engine. Every picture from Blender and from the engine goes through [one curve](engine-steps.md#one-curve-for-every-picture).

## Camera and light

**All settings are guesses**, including surface and density values. Use 16:9 and full-frame equivalent lenses. Ratios compare sky and direct sun illuminance outdoors. The Landing's sun is measured from the picture: its disc stands about 80 of 540 pixels above the far waterline, which lies 1–2° below the true horizon. A place's own `look.json` replaces its row here once it is modelled. Measure shadow depth in stops on matching matte patches before tone mapping, including cover and bounce.

| Target | Height / lens | Sun height and colour | Sky to sun | Shadow |
| --- | --- | --- | --- | --- |
| 01 Landing | 1.45 m / 28 mm | 5°, warm 3,800 K | 1:5 | 2–3 |
| 02 Waterline | 1.20 m / 35 mm, down 55° | Same as 01 | 1:5 | 3 under hull |
| 03 Square | 1.55 m / 28 mm | 58°, hard 5,500 K | 1:5 | 2–3 |
| 04 Boy and laugh | 1.15 m / 50 mm | 60°, 5,500 K behind eave | 1:5 | 1 across face |
| 05 Parents | 1.40 m / 40 mm | 45°, warm 4,900 K outside | 1:4 | 1–2 across faces |
| 06 Spring | 1.28 m / 28 mm | 55°, 5,400 K through gaps | 1:4 | 3–5 |
| 07 Fire | 1.03 m / 35 mm | No sun, one 1,900 K fire | Sky only beyond fire | 4–6 to drum |
| 08 Lisbon | 1.61 m / 32 mm | 35°, 5,800 K through cloud | 2:1 | 2 in doorways |
| 09 Fight | 1.38 m / 28 mm | 30°, 5,600 K in rain | 2:1 | 1–2 |

## What to match

Use perceptual roughness from 0 to 1. Start at 512 texels per metre on buildings, 1,024 on paths and cloth, 2,048 on close props and 4,096 on faces. Tile finer normals independently. Count loose pieces larger than a thumb per square metre.

1. **Landing.** Keep the boy's route to Dad clear at 160 pixels wide. The early Cycles bank shines too far inland. Confine the broken sun path to water and flooded prints. Cut gaps in thatch and mangrove silhouettes. Haze the far bank. Leave the pale shaft under the second net. Vary the scatter of 3–6 scraps on the path and 30–50 chips by Dad.
2. **Waterline.** Mask the hull interior. Show mud through a hand's depth of water, then let brown silt hide it. Break reflections around stakes. Trap bubbles by leaves. Vary print depth and collapse the rims. Dry clay 0.72–0.92, wet silt 0.18–0.38, pools 0.04–0.10.
3. **Square.** Cast leaf shapes over swept clay. Warm the rafters with ground bounce. Darken post feet. Keep 0–2 leaves in the open and 15–25 against buttresses. Workers can move.
4. **Boy.** Fit lids around the eyes. Shadow warm whites with lashes. Break up brows with stray hairs and the hairline with tight coils. Dust may move. **Laugh.** Lift cheeks into lids. Vary the opening but keep two wider incisors and smaller uneven teeth receding into shadow.
5. **Parents.** Keep Mum's glance and fingers on the wet stroke. The curve can change. Run drying clay to her elbow. Separate Dad's strip seams from folds. Cluster 4C curls along growth and expose scalp at partings. Cheeks 0.50–0.60, brow 0.35–0.45, sweat beads 0.12–0.22.
6. **Spring.** Keep gaps dark between trunks. Let light through thin leaf edges. Shafts can shift with the branches. Use leaf roughness 0.40–0.65 dry and 0.15–0.30 wet. Cluster 40–80 fallen leaves along the path edge.
7. **Fire.** Light faces from below. Double distance and quarter direct light. Smoke can drift. Keep the net legible against Dad's knee without a second lamp.
8. **Lisbon.** Keep the Tagus visible between working doorways. Traders can swap positions. Pool sky reflections in ruts. Use stone roughness 0.55–0.78 dry and 0.20–0.36 wet.
9. **Fight.** Read the parry over the shoulder. Plant the foot before mud flies. Trace one cut to blade and ground. Fresh blood 0.15–0.25. Blur the swing and splash only. Model a **3 cm diameter** spear shaft. The picture makes it twice too thick.

**Turnarounds.** Align ears to brows first. Dad's profile ear rides slightly high and his nose projects more than the three-quarter view suggests. The boy's full-length profile rounds his forehead. Use the head row for his hairline and nose, the lower row for the wrapper. Tie it on his left shoulder even though 01 reverses the knot.

**Dad standing.** Use `target_05-dad-standing.png` for the clothed front, back and side.
Keep the face from the head turnaround. The indigo hangs from his left shoulder and
wraps the ribs on both sides. The roll dips across the belly. Folds run diagonally
from the left hip, then fall straight to a frayed edge about 12% of his height above
the ground. Pairs of pale threads follow the warp at intervals of about 11 cm.

## What fits in a frame

These 8-bit sRGB references cannot prove HDR. In 05, 06, 08 and 09, 2.1–3.8% of pixels fall below L* 5. Keep the [daylight limit](art-direction.md#rules-to-check-against-a-screenshot) of 2% when matching them.

At [2560×1440 and 60 fps on M2 Max](plan.md#targets), allow 16.7 ms per frame and aim for 14 ms on the GPU. This is a budget, unmeasured here. Our engine is unlikely to sustain full dynamic path tracing, strand shadows on every head and simulated water around every hull together. Start with baked bounce, nearby contact shadows, masked foliage, hair cards, a reflected creek plane and local ripple normals. Keep lighting in linear floating point. On an HDR display verify that water glints rise above diffuse white while weave and shaded faces stay legible. Time the walk from path to shelter.
