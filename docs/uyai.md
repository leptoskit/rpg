# Uyai at the painted wall

Uyai is four. The two puffs, the look up to her brother and the small
smear of white clay on her nose carry across the courtyard. Use
`target_uyai_portrait.png` for her face and `target_uyai_standing.png`
for her size and the direction of the folds. Use the game's boy in
the comparison. The boy in the drawing only gives her height.

She has the [village skeleton](character-portraits.md) with her own
pivots, a shorter leg below the knee and a rounder face. Both layers
of cotton stay on in every export. The woven piece hangs from the
left shoulder. Its ends overlap below the arm. A fitted lining closes
the side beneath the overlap. Both layers share one draw.

The cream stripes on the lower wrap follow height above the standing
hem. Keep the outer end clear of the turn underneath it. If the two
ends cross as the knee rises, the stripe breaks into a chequerboard.

## Play the clips

Load one dressed level and `uyai_clips.glb`. The latter binds the
cloth controls by name. Keep the actor and library from the same build.

* `idle` matches the actor's `Stand`. The two moving loops travel at
  1.1 m/s in `walk` and 2.6 m/s in `run`. Start the run at the walk's
  cycle boundary. A raw blend straightens the knees and lowers the soles.
  Ground the pelvis against the supporting foot during the change.
* Stand with the wall behind her. Use `sit_down`, then `sit`, then
  `get_up`. Both knees fold together and the feet turn to her right.
  The left and right sides of the hem travel different distances.
  The rise retraces the seated folds on a shorter clock. Use `lean`
  from standing.
* `look_hand`, `eat` and `take` return to rest. In `point` she keeps
  her finger still and looks back at her brother.
* For `pinch`, put her brother in `Stand` 408 mm to her right
  (−X in the actor's glTF frame). They face the same way. Turn the
  pair about one origin. Her fingers close at phase 0.41 and open
  from 0.42 to 0.49 as he recoils. She keeps looking up while her
  arm withdraws. His [flinch](motion.md) plays once at closure.

The game loads only `pinch` from a separate file, keeping the fitted
library intact. Build it from the original standing rig before the lap
fit, with the same Python environment as the child clips. Check the
digest against [people.rs](../crates/rpg_game/src/people.rs).

```sh
work=$(mktemp -d)
PYTHONPATH=art/blender/people python3 - "$work/uyai_pinch_1.glb" <<'PY'
from pathlib import Path
import sys
from uyai_clips import Body, gesture, glb

body = Body(Path("out/art/uyai-real/sunny03/uyai_L0.glb"))
glb.write(Path(sys.argv[1]), body, [gesture(body, "pinch")], "Uyai's pinch, authored for the game.")
PY
sha256sum "$work/uyai_pinch_1.glb"
cp -n "$work/uyai_pinch_1.glb" out/motion/ready/
```

## Build and check

Start with the [portrait sources](character-portraits.md) and the
[child library](motion.md) in the art pack. Blender 5.1 runs the
modelling and fitting steps. Use the motion environment with NumPy
and SciPy for the clip writer. The rig checks the source library's
SHA-256 before mapping its joint axes. Two Kinder-Gator captures
provide the strides. The wall poses and gestures are authored here.

```sh
set -eu
art=out/art
dest=$art/uyai-real/build
people=art/blender/people
export PEOPLE_SOURCES="$art/people-study/downloads"
mkdir -p "$art/uyai-real"
mkdir "$dest"

run_uyai() {
  script=$1
  shift
  timeout 720 blender -b -t 4 --factory-startup --python-exit-code 1 \
    -P "$people/$script.py" -- "$@"
}
for level in 0 1 2 3; do
  run_uyai uyai_game "$art" "$dest" --size 2048 --level "$level"
done
python3 "$people/uyai_clips.py" "$dest/uyai_L0.glb" \
  out/motion/ready/child_6.glb "$dest/motion"
run_uyai uyai_lap "$dest" "$dest/motion/uyai_clips.glb" "$dest/fitted"
```

Pass `--clean` to all four invocations of `uyai_game` to bake the
other nose atlas. The change is in base colour and roughness. There
is no extra mesh, material or draw.

From the repository root, run the contact checks on the fitted
files. Keep the same shell function and paths.

```sh
for level in 0 1 2 3; do
  run_uyai uyai_contact "$dest/fitted/uyai_L$level.glb" \
    "$dest/fitted/uyai_clips.glb" --plant
done
```

The check samples the source keys and subdivides gaps longer than
1/60 second. It measures crossings and casts rays to both hidden
edges from eight directions at 6 cm, 40 cm and 117 cm. At L0 to L2
it also checks that the overlapping ends stay at least 3 mm apart
throughout the bottom 25 cm, including between triangle edges. `--plant`
lifts only the halfway blends and reports the required offset.
The four 200 ms transitions are idle into walk, walk into run, idle
into sitting down and rising into idle. Omit the flag to measure raw
interpolation. The twelve authored actions stay untouched in both modes.

The fitted L0 with the clips attached is for inspecting the animation.
Pack just the four actors and the separate library. Keep the source
list and credit and licence files beside them.

```sh
src=$dest/fitted
mkdir "$dest/sealed"
for level in 0 1 2 3; do
  file=uyai_L$level.glb
  timeout 420 blender -b -t 4 --factory-startup --python-exit-code 1 \
    -P art/gpu_textures.py -- "$src/$file" "$dest/sealed/$file"
done
cp "$src/uyai_clips.glb" "$src"/*.txt "$src/sources.toml" "$dest/sealed/"
(cd "$dest/sealed" && sha256sum *.glb *.txt *.toml > SHA256SUMS)
run_uyai skin_pack "$dest/sealed" "$src/uyai_L0.glb" "$dest/game" --ear-x 0.065
```
