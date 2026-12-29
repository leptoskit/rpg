---
name: photoreal-look
description: Judge, light and grade a frame of this game against its target picture and art direction, in calm scenes and in fights. Use when lighting a scene, setting a time of day, tuning sky, haze, shadows, exposure or tonemapping, lighting a character's face, making blood, wounds, smoke or hit effects, reviewing a render or screenshot, or deciding why a frame looks flat, muddy, dated, plastic, fake, noisy, cute, grimy or wrong.
---

# Photoreal look

The look is in [docs/art-direction.md](../../../docs/art-direction.md): palettes, light tables and the numbered rules. This skill is the working method. Take values from there, not from memory. The village's skies always have cloud in them, and rain and harmattan have their own rows.

**In one line:** the village, on the wet, green Nigerian coast, is red earth below and gold thatch above; Lisbon is pale stone below and red roofs above. One real sun and sky light everything. Highlights shape dark skin.

## Judge a frame

Render at the target's camera, with the interface off, and **open the image**. Do not judge from code or settings. Know which gate you are at: [Cycles beside the target, then the engine beside Cycles](../../../docs/art-direction.md#draw-the-target-then-match-it). Label the picture `target_`, `cycles_` or `engine_`.

1. **Put the two side by side** at the same size. Write down the first three things that give yours away, before you analyse anything.
2. **Look at the light.** Does every object in sun cast a shadow of its own shape? Does shade change colour near the ground, under an eave, beside a wall? Flat shade is the most common fault.
3. **Look at one surface up close.** Does its colour, height and roughness vary at every scale? Can you find the same mark twice?
4. **Look at the ground contact** under feet, pots and posts. Things should darken, dent and dirty what they touch.
5. **Look at the edges.** Razor-sharp, dead straight, or showing polygons?
6. **Look at the air.** Is the distance softened, and does haze glow towards the sun?
7. **Look at every face**, in colour and in grey. Can you see brow, cheek and jaw? Does the head stand out from what is behind it? If the person speaks, look again while they smile: teeth, gums and the dark behind them.
8. **Shrink it to 160 pixels wide.** Can you name the place and the focus?
9. **Watch two seconds of it moving.** Anything that shimmers, crawls or stands still when the wind blows is wrong.
10. **Run the numbered rules** in the art direction, with an eyedropper where they give a number.
11. **List the differences** from the target in plain words, worst first, and say whether each belongs to the asset, the light or the renderer. A review that finds nothing wrong has not looked.

## Light a scene

Work in this order, and stop as soon as the frame reads:

1. **Pick the row** for the place and time, and enter its values: sun height, lux, exposure, visibility.
2. **Turn off everything but the sun.** Turn the sun, or the camera, until shadows describe the shapes. In the village, noon shadows pool; in Lisbon they stripe.
3. **Add the sky as the only other light**, from the same sky the player sees. Do not tint or lift the shade by hand. If shade is flat or black, bounced light is missing: fix that, not the colour.
4. **Set exposure** from the table, so that the approved sky looks as approved. Then check that pale cloth and dry clay in the sun keep their detail.
5. **Add haze** at the visibility in the table. It should glow towards the sun.
6. **Place the people** (below).
7. **Add fires and windows** last, in real units.
8. **Grade by a small amount.** If the grade does the heavy work, the light is wrong.

Change one thing at a time, and keep the before and after images from the same camera.

## Light dark skin

- Brighter is not the answer. Give the skin something large to reflect: sky, a sunlit wall, cream cloth, a fire.
- Move the person or the camera before you add a lamp: the edge of a veranda, beside a sunlit wall, near a fire.
- If you must add light, add at most one stop, large and soft, from where light could really come. A bright outline all round looks fake.
- Too grey or chalky: too much fill, or scattering tuned for lighter skin.
- Too flat: roughness is uniform. Fix the map.
- Plastic: roughness is too low everywhere.
- Lost against the wall: move the character, or put cloth, sky or lit thatch behind them. Burnished earth and brown skin are nearly the same colour.
- Check all four family members in every mood. Light that suits only the lightest face is not finished.

## Judge a fight

The world stays warm and the harm is exact. Take one still at contact and another ten seconds later, then run rules V1 to V10.

1. **Switch blood off first.** Pose, timing and camera must already say who was hit and how hard. If they do not, fix those. More blood will not help.
2. **Switch it on.** Drops along the weapon's path, a wound that wells and runs, no mist except from a gun.
3. **Look at the colour in sun and in shade.** Never pink or orange. In shade it is nearly black, and reads by its shine.
4. **Look at it on every skin.** Blood shows by shine and redness on dark skin, and by darkness on light skin.
5. **Look at the world behind.** Sky and ground should be the colours they were before.
6. **Look again after two minutes.** The marks should be there, duller and dry.

Never use a grey filter, a red border or blood on the lens. Children are never struck, wounded or bled.

## What is wrong with this frame?

| It looks | Usual cause | First thing to try |
| --- | --- | --- |
| Flat | No bounced light or no occlusion, or the sun behind the camera | Check both are on, then turn the sun 45–60° to the side |
| Ten years old | One flat ambient colour, no shadow on the ground, one roughness, no haze | Fix in that order |
| Like a game asset | Clean edges, no wear, a visible repeat | Scanned base, break the edges, dirty the contact, vary at metre scale |
| Muddy | Middle values everywhere | Lighten ground and haze, darken the foreground |
| Harsh | Bounced light is missing, or exposure is wrong for the subject | Check the bounce, then expose for the subject |
| Like a toy on a table | No haze, no contact darkening | Add both |
| Noisy | Shimmer: detail finer than a pixel, or missing mips | Fix mips, roughness from normals and anti-aliasing. Do not blur the texture. |
| Plastic | Uniform roughness | Vary it by material and wear |
| Washed out | Haze or bloom too strong, tonemap greys the colours | Bloom first, then haze, then the tonemap |
| Generic | No band or grid, no place in it | Return to the references for this coast |
| Like savanna, in the village | Clear sky, dry ground, no forest or water in view | Cloud, wet surfaces, the forest wall, the creek |
| Dead | Nothing moves | Wind on leaves, cloth and smoke, all one way |
| Cute, in a fight | Too many drops, bouncing bodies, no reaction | Less blood; hold the hit; add weight |
| Grimy, in a fight | Brown grade, dirt everywhere, noisy wounds | Restore the light's values; check the wound against its reference |
| Blood is lost | Red earth behind it, or no shine | Move to pale ground or cream cloth; add a highlight |

## Performance is part of the look

Give machine, device, resolution, render scale, scene and frame time with every render. Budgets are in [docs/research/realism.md](../../../docs/research/realism.md#6-new-budgets). If an effect does not show in a side-by-side at playing distance, cut it.

Check the WebGL2 version of the same shot. It must be the same place at the same time of day, with fewer leaves.

## Before you say it is done

- [ ] It stands beside its target, and the differences are listed, worst first.
- [ ] Both gates were run, or you say which one was not. Every picture is labelled.
- [ ] Before and after come from the same camera.
- [ ] The numbered rules pass, or the exception is explained.
- [ ] Every face that matters passes in greyscale.
- [ ] Frame time is stated, or you say it was not measured.
- [ ] Nothing resembles a design from another game. Images are linked, never committed.
