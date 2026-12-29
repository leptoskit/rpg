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

The portrait uses metres, Z up and negative Y forward. ICT and MHR use
Y up and positive Z forward. Keep source indices through the neck bridge.
The [anthropometry study](https://discovery.dundee.ac.uk/ws/files/76389159/Facial_Anthropometry_Measurements_Using_3D_Stereophotogrammetry_Analysis_Among_Nigerians.pdf)
informed Dad's size constraints. [Code My Crown](https://www.unilever.com/files/code-my-crown-dove-unilever-guide.pdf)
informed the groom. No guide assets are included.
