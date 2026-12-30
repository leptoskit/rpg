# Mum’s walking wrapper

Use the four dressed [portrait exports](../art/blender/mum.py) and the
[recorded clips](motion.md#mums-clips). All four levels use one library.
Play `walk_wrapped` by default. Crossfade into `walk` at the same fraction
of its cycle. For `sit_down`, put the back of her hips 27 cm in front of
a 41 cm seat. The library leaves out the two 180° turns. The four carry
and grip layers keep their original joint channels.

The two turns of cotton overlap in front. Follow the leading knee, then
let the lower edge lag as the shin swings back. The inside layer supports
the free vertical edge. The seated lap comes from a 49 × 31 panel settled
against both hands. Three poses on the way down carry the cloth around
the knees before the seat takes her weight. Three more follow the deeper
bend when she reaches for the ground.

The top folds back to a continuous ring on the ribs. The inner edge
shares the skin's positions and joint weights. Only the outer edge moves
with the folds. On levels two and three, the packed skin and cotton maps
stop at 512 px and the cotton loses its weave normal.

## Build from the dressed exports

Use Blender 5.1 and KTX-Software 4.4. Keep the [sources and notices](character-portraits.md)
beside the actors. The motion library carries the capture credits in
`asset.copyright`. Use a fresh output directory for each build. Here
`head20` is the approved set of four `mum_L?.glb` files.

```sh
set -eu
art=out/art
base=$art/mum-real
dest=$base/build
src=$dest/fitted
people=art/blender/people
export PEOPLE_SOURCES="$art/people-study/downloads"
mkdir "$dest"

run_people() {
  script=$1
  shift
  timeout 720 blender -b -t 4 --factory-startup --python-exit-code 1 \
    -P "$people/$script.py" -- "$@"
}
run_people mum_game "$base/head20" out/motion/ready/mum_1.glb "$src"
run_people cotton "$dest/cotton" "$src"/mum_L?.glb
run_people cloth_normals "$src/mum_clips.glb" "$dest/final" "$dest"/cotton/mum_L?.glb
run_people mum_contact "$src/mum_clips.glb" "$dest/contacts.csv" "$dest"/final/mum_L?.glb
mkdir "$dest/game"
for level in 0 1 2 3; do
  file=mum_L$level.glb
  timeout 420 python3 art/gpu_textures.py "$dest/final/$file" "$dest/game/$file" --target bc7
done
for dir in "$dest/final" "$dest/game"; do
  cp "$src/mum_clips.glb" "$base"/CREDITS.txt "$base"/sources.toml \
    "$base"/ict-facekit.txt "$base"/mhr-*.txt "$dir/"
  cp art/motion/sources.toml "$dir/motion-sources.toml"
done
```

## Read the contact report

The CSV gives the key number, including half keys. For each of 47
transitions, samples 0–6 are equal blends of the last seven poses with
the next seven. The two walks also mix at 73 points over a full cycle.
Each pose includes the local bone transforms and all 16 cloth controls.

For each crossing cloth triangle the check measures depth at the corners,
edge midpoints and centre. Where cloth and skin share a vertex, the two
faces must straddle each other's planes to count as a crossing. A sample
fails above 5 mm or if a camera sees an open calf edge. The calf cameras
are 40 cm above ground every 30° on a 2.6 m circle.

For the neckline, carry the skin vertices and triangle centres below the
standing edge through every pose. Cast to them from 40 cm in front, low
in front and on both sides. Where her head would meet the lens, test both
sides of it at the same radius. The check fails on any visible point or
if the inner fold lifts 0.01 mm from its matching rib vertices. The CSV
gives the ray counts and largest separation. These samples cannot prove
continuous clearance between frames. Inspect all levels in motion, especially the
hand against the knee and the rear edge on the way up. Compare Cycles
with the engine after [fitting the normals](character-portraits.md).
