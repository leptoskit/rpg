---
name: stylised-3d-look
description: Judge, light and grade a frame of this game against its art direction, in calm scenes and in fights. Use when lighting a scene, setting a time of day, tuning sky, haze, shadows, exposure or tonemapping, lighting a character's face, making blood, wounds, smoke or hit effects, reviewing a render or screenshot, or deciding why a frame looks flat, muddy, noisy, cute, grimy, generic or wrong.
---

# Stylised 3D look

The look is in [docs/art-direction.md](../../../docs/art-direction.md): palettes, light tables and the numbered rules. This skill is the working method. Take values from there, not from memory. The village's skies always have cloud in them, and rain and harmattan have their own rows.

**In one line:** the village, on the wet, green Nigerian coast, is red earth below and gold thatch above; Lisbon is pale stone below and red roofs above. Shadows are cool, never black. Highlights shape dark skin.

## Judge a frame

Render at the game camera, with the interface off, and **open the image**. Do not judge from code or settings. Then, in this order:

1. **Shrink it to 160 pixels wide.** Can you name the place and the focus? If not, fix composition and light. Do not add detail.
2. **Turn it grey.** Foreground, middle and distance should be three groups. The strongest contrast should sit on the focus.
3. **Look at the shadows.** Are they coloured and open? Black shadows mean too little fill. Grey ones mean fill with no colour.
4. **Look at every face.** Can you see brow, cheek and jaw in greyscale? Does the head stand out from what is behind it?
5. **Look at the ground contact** under feet, pots and posts.
6. **Look for noise.** Anything that sparkles or crawls is too fine for its distance.
7. **Run the numbered rules** in the art direction, with an eyedropper where they give a number.
8. **Say what is wrong** in plain words, worst first, with the rule number. A review that finds nothing wrong has not looked.

## Light a scene

Work in this order, and stop as soon as the frame reads:

1. **Pick the mood row** for the place and time, and enter its values.
2. **Turn off everything but the sun.** Turn the sun until shadows describe the shapes. In the village, noon shadows pool; in Lisbon they stripe.
3. **Add sky and ground light.** Set the fill so that lit : shade on a matte wall matches the table. Bounce comes from the ground's own colour.
4. **Add haze** until the three depth layers separate, then take a little away.
5. **Fix exposure** on the main surface, not on the sky. Hold automatic exposure to a narrow range, or it will undo the mood.
6. **Light the people** (below).
7. **Add fires and windows** last. They are accents.
8. **Grade by a small amount.** If the grade does the heavy work, the light is wrong.

Change one thing at a time, and keep the before and after images from the same camera.

## Light dark skin

- Brighter is not the answer. Give the skin something large to reflect: sky, a sunlit wall, cream cloth, a fire.
- Keep lit : shade on a speaking face to 2 : 1 or less.
- Use a rim tinted with the sky, strongest from above. A white outline all round looks cheap.
- Too grey or chalky: too much fill, or scattering tuned for lighter skin.
- Too flat: roughness is uniform. Fix the map.
- Plastic: roughness is too low everywhere.
- Lost against the wall: move the character, or put cloth, sky or lit thatch behind them. Burnished earth and brown skin are nearly the same colour.
- Check all four family members in every mood. Light that suits only the lightest face is not finished.

## Judge a fight

The world stays warm and the harm is exact. Take one still at contact and another ten seconds later, then run rules V1 to V10.

1. **Switch blood off first.** Pose, timing and camera must already say who was hit and how hard. If they do not, fix those. More blood will not help.
2. **Switch it on.** One ribbon along the weapon's path, a few big drops, very few specks.
3. **Look at the colour in sun and in shade.** It must never be black, pink or orange.
4. **Look at it on every skin.** Blood shows by shine and redness on dark skin, and by darkness on light skin.
5. **Look at the world behind.** Sky and ground should be the colours they were before.
6. **Look again after two minutes.** The marks should be there, duller and dry.

Never use a grey filter, a red border or blood on the lens. Children are never struck, wounded or bled.

## What is wrong with this frame?

| It looks | Usual cause | First thing to try |
| --- | --- | --- |
| Flat | Sun behind the camera, or too much fill | Turn the sun 45–60° to the side |
| Muddy | Middle values everywhere | Lighten ground and haze, darken the foreground |
| Harsh | Lit : shade above 4 : 1 | Raise the sky and ground light |
| Like a toy on a table | No haze, no contact darkening | Add both |
| Noisy | Texture detail too fine or contrast too high | Blur the texture; lower normal strength |
| Plastic | Uniform roughness | Vary it by material and wear |
| Washed out | Haze or bloom too strong, tonemap greys the colours | Bloom first, then haze, then the tonemap |
| Generic | No band or grid, no place in it | Return to the shape rules |
| Like savanna, in the village | Clear sky, dry ground, no forest or water in view | Cloud, wet surfaces, the forest wall, the creek |
| Dead | Nothing moves | Wind on leaves, cloth and smoke, all one way |
| Cute, in a fight | Too many drops, bouncing bodies, no reaction | Fewer, larger shapes; hold the hit; add weight |
| Grimy, in a fight | Brown grade, dirt everywhere, noisy wounds | Restore the mood's values; three clean wound shapes |
| Blood is lost | Red earth behind it, or no shine | Move to pale ground or cream cloth; add a highlight |

## Performance is part of the look

Give machine, device, resolution, render scale, scene and frame time with every render. Budgets are in [docs/research/graphics.md](../../../docs/research/graphics.md#budgets). If an effect does not show in a side-by-side at playing distance, cut it.

Check the WebGL2 version of the same shot. It must be the same place at the same time of day, with fewer leaves.

## Before you say it is done

- [ ] You opened the image, and said what is still wrong.
- [ ] Before and after come from the same camera.
- [ ] The numbered rules pass, or the exception is explained.
- [ ] Every face that matters passes in greyscale.
- [ ] Frame time is stated, or you say it was not measured.
- [ ] Nothing resembles a *Fable* design. Images are linked, never committed.
