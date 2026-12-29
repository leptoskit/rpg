# Realistic people

How to make photoreal people for this game, what we may ship, and what the engine must add. Licences and pages were read on 29 December 2026. This is engineering research, not legal advice.

## Recommendation

**Build every person on two open scan models, and make the skin, eyes, hair and cloth ourselves in Blender.**

1. **Head: [ICT-FaceKit](https://github.com/USC-ICT/ICT-FaceKit)** (MIT). It holds 100 ways a real scanned head can vary, with 57 face shapes, 32 separate teeth, gums, tongue, eyeballs and lashes.
2. **Body: [Meta MHR](https://github.com/facebookresearch/MHR)** (Apache-2.0). It is built from 7,110 body scans, with 7 levels of detail and twist bones. It must be bound to [our one skeleton](motion.md#the-skeleton) in place of its own 127 joints, which is not done yet.
3. **One mesh.** We solve the face for published averages of [Nigerian men aged 25 to 50](https://discovery.dundee.ac.uk/ws/files/76389159/Facial_Anthropometry_Measurements_Using_3D_Stereophotogrammetry_Analysis_Among_Nigerians.pdf), vary it at random, and join it to the body. A new adult face takes seconds and is nobody's likeness.
4. **Children are sculpted by hand on the same mesh**, so they keep its rig and face shapes. No option here gives us the boy. [MakeHuman](https://github.com/makehumancommunity/mpfb2) or [Anny](https://github.com/naver/anny) can set a child's body proportions, but not the face.

**Decided on 29 December 2026:**

- **MIT, Apache-2.0 and BSD are allowed** for models, rigs and data, as well as CC0 and CC BY. We keep each licence text and notice in `assets/notices/<catalogue id>.txt`, and they ship with the game.
- **MetaHuman: considered and declined for now.** It is the strongest rival for adults. But it has no child, so one family would be made in two different ways. It also needs an Epic account and an Unreal install.

## The proof: Dad

One man, head and bare torso, built only from the parts above and rendered in Blender Cycles beside [his target](../look-targets.md). It is one mesh of 17,064 vertices before smoothing, with about 125,000 hairs, down included. **This is an offline render. It passes no engine gate.**

**Beside the target he still looks computer-made, and the target looks like a photograph.** The base models are sound. Matching the target needs sculpting and painting on top. A photograph of a Nigerian man in open shade shows the same gaps: his eye whites are darker, and the shadows on his face are deeper.

**What holds up:** he reads as a particular man. Close up, the skin, sweat, coiled beard and brown irises are convincing. The neck shows no seam.

**What is still wrong, worst first:**

1. **He is not yet the target man.** The target has a heavier brow, a broader nose, deeper eye sockets and fuller cheeks. That needs sculpting, not more solving.
2. **The skin is too even and too glossy.** It lacks veins, scars and blotches. The sweat shine comes in patches, and muscle and collarbone are soft.
3. **The hair blurs together.** The target's curls are separate springs with gaps between them. Our brows look combed.
4. **The eyes are too clean.** The whites are too bright, with too little shade and too few veins. The upper lids have no crease, and their lashes lie flat.
5. **The smile lacks its creases.** The cheeks lift and the eyes narrow, but no fold runs from nose to mouth. Expressions need wrinkle maps.
6. **The teeth are close, not finished.** They are separate and uneven, but look dry and flat, with dark gaps at the sides. The gums do not show in this smile, so we have not judged them.

**Three tests of the route:**

| Test | Result |
| --- | --- |
| Turn the hand over by 150° | With one forearm bone the arm pinches to **42%** of its thickness near the wrist. With MHR's twist bones it keeps **94%**. This is what wrung the old boy's wrist. |
| Push the face to a child's measurements | It reaches a slim teenager, not a boy of eight. The scans are all adults, so the neck, jaw and brow stay adult. |
| Export to GLB | Works: head 26,719 vertices and 52,220 triangles with 57 shapes; body 36,874 triangles with 127 joints, at most 4 per vertex; 11.3 MB without textures. Not loaded in LeptosKit. |

## The options compared

"Web" asks whether we may send the model to a browser, where anyone can extract it. Every asset stays outside the repository.

| Option | How real; West African faces | Children and teeth | May we ship it, and on the web? | Verdict |
| --- | --- | --- | --- | --- |
| **ICT-FaceKit Light** | Real scanned shape. Good once solved for our measurements. No skin texture. | Adults only. Teeth, gums and tongue are separate. | **Yes, yes.** MIT | **Heads** |
| **Meta MHR** | Best open body. Generic face. | No one under age in the scans. One closed skin: no eyes, teeth or mouth. | **Yes, yes.** Apache-2.0 | **Bodies** |
| [MakeHuman, MPFB](https://github.com/makehumancommunity/mpfb2/blob/master/LICENSE.md) | Hand-made. Its "African" face is a caricature. Skins are about 2.8 texels/mm with light baked in. | All ages. Simple adult teeth. | **Yes, yes.** Output and core assets CC0 | Proportions only |
| [Anny](https://github.com/naver/anny) | MakeHuman's shapes, and its authors say they carry its stereotypes | Infant to elder | **Yes, yes.** Apache-2.0 code, CC0 data; avoid its SMPL-X option | Proportions only |
| [MetaHuman](https://www.metahuman.com/license) | Best ready-made face | No child found; a [third party sells one](https://athiangames.com/docs/metahuman-children). Teeth not tested. | **Yes** in any engine. Web is **probably** fine; ask Epic. | Declined for now |
| [3D Scan Store](https://www.3dscanstore.com/terms-and-conditions-licensing) | Real people at up to 16K, dark skin included | Adults | **Yes** for one game. Bars release under open-source licences. Web unclear. | Skin reference, if bought |
| [HumanScanRepository](https://humanscanrepository.com/licensing-guide/) | Real scans with expressions, €19.25 each on sale | Not checked | **No web.** | Rejected |
| [Character Creator](https://www.reallusion.com/license/content.html) | Good, artist-made | Not tested | **Yes** for exportable content. Its page contradicts itself on how many. | Not needed |
| [Daz](https://www.daz3d.com/eula) | Good | Not tested | Needs an extra licence per item, and files players cannot extract. **No web.** | Rejected |
| [SMPL-X](https://smpl-x.is.tue.mpg.de/modellicense.html) | Research standard | Not tested | **No.** Non-commercial; paid licence through Meshcapade. The [2023 Open FLAME head](https://flame.is.tue.mpg.de/download.php) is CC BY 4.0, without teeth. | Rejected |
| [Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox) | Clothed game figures, low detail up close | Four children | **Yes, yes.** MIT | Distant crowds |
| [Blender Studio base meshes](https://www.blender.org/download/demo-files/) | Clean sculpts, no skin or rig | Not checked | **Yes, yes.** CC0 | Sculpting reference |
| Image to 3D: [TRELLIS.2](https://github.com/microsoft/TRELLIS.2), [Hunyuan3D 2.1](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/main/LICENSE) | One lump: no eyes, mouth or edge loops | — | MIT; Hunyuan3D bans use in the EU, UK and South Korea | Rejected. TRELLIS.2 needs an NVIDIA card. |
| [SAM 3D Body](https://github.com/facebookresearch/sam-3d-body/blob/main/LICENSE) | Pose from a photo, on MHR | Not tested | Its materials stay under Meta's SAM licence | Pose reference |

**Children's teeth.** At eight, a child has large new front teeth beside milk teeth ([eruption chart](https://www.aapd.org/globalassets/media/policies_guidelines/r_dentalgrowth26.pdf)). No option we opened has these. Because ICT's teeth are separate pieces, we can shrink, swap or remove each one. Smile shapes must also be redone for the boy: adult ones pull the skin where an adult's cheeks are thin.

### Licence evidence

- **MetaHuman.** [Its FAQ](https://www.metahuman.com/license): "MetaHumans can be used with any engine or creative software." Free under $1 million revenue, then a seat licence. Unreal EULA §4(a)(i): characters you make "remain Non-Engine Products even if included in Products that use or rely on other video game engines". §4 also says players may not put licensed technology in their own products, and §6 bars training AI on MetaHumans. Epic's page refused us, so we read a [copy on Steam](https://store.steampowered.com/eula/3855380_eula_0).
- **HumanScanRepository:** "No public web or browser application that downloads the 3D model to visitors (WebGL, Three.js), also not a reduced or rigged version."
- **Daz EULA §3.0:** content must not be able to be "separately exported, extracted, or de-compiled".
- **ICT, MHR, Anny, MPFB:** read in each repository. MHR's downloads carry the Apache-2.0 text too.

**If the owner wants real skin scans:** 3D Scan Store's [dark-skinned male head 38](https://www.3dscanstore.com/sd-heads/retop-head-scans/male-3d-model-retopologised-head-scan-38) is £16 on sale (£39.99 list), plus £187.50 for one commercial game. Buy it only after they confirm web delivery in writing. We would gain real pores to match.

## People touching things and each other

- **Gripping, planted feet and reaching** need no dataset: layered animation, two-bone IK, a pinned foot and about 20 hand poses. LeptosKit has IK code that [nothing calls](../engine-gaps.md#written-but-nothing-calls-it).
- **Two people in contact** (a hug, a grapple, lifting a child) should be authored as pairs in Blender. IK then pins hands to named points on the other body.
- **Research data we cannot ship:** [GRAB](https://grab.is.tue.mpg.de/license.html), [ARCTIC](https://arctic.is.tue.mpg.de/license.html), [AMASS](https://amass.is.tue.mpg.de/license.html) and [MANO](https://mano.is.tue.mpg.de/license.html) are non-commercial. [InterHuman](https://github.com/tr3e/InterGen) is CC BY-NC-SA.
- **[Kimodo](https://github.com/nv-tlabs/kimodo)** is the open model to try. Its code is Apache-2.0, and its SOMA models are for commercial use under NVIDIA's licence. It makes single-person motion. [BONES-SEED](https://huggingface.co/datasets/bones-studio/seed) is free only below $1 million revenue and ends if we pass it.
- **Clothes** should move with bones first. Simulate only loose cloth, on the nearest people.

## What the engine must add, in order

LeptosKit was read at `18aa26937`, not run. It already accepts 64 face shapes, 256 joints and 8 joints per vertex, so these people fit.

1. **Real light on faces**: sky lighting baked from the scene, and small-scale shadow under lids, nose, lips and hair. Without it nothing below will read.
2. **Dark skin**: two highlights of different sharpness, a tiling pore map, and roughness that follows oil, sweat and dust. Scattering must be set per person, because [light travels less far in darker skin](https://arxiv.org/abs/2611.14451). Today's scattering is a simple wrap that would turn it chalky.
3. **Eyes**: a clear cornea over a sunken iris, a wet line, and shade from the lids.
4. **Mouth**: darkness that deepens towards the throat, wet teeth and gums, and light through the tooth edges.
5. **Hair as cards** with smooth edges and a strand highlight, over a darkened scalp. This suits short coils, cornrows and shaved patterns. Leave real strands until later: [*Indiana Jones*](https://advances.realtimerendering.com/s2025/content/Strand%20Hair%20in%20IJGC%20-%20Final%20Slides%20(Post-Conference).pdf) spends about 1.9 ms on them on current consoles, more than our whole 1.5 ms for characters.
6. **Wrinkle maps and corrective shapes** driven by the face and the joints, with twist bones computed at run time.
7. **Smaller face shapes.** At 16 bytes per vertex per shape, one head takes 24 MB on the GPU. Keeping only the vertices that move brings it near 9 MB.
8. **Cloth simulation** for the nearest two people, on desktop.

## Budgets

- **[MetaHuman](https://dev.epicgames.com/documentation/metahuman/platform-support-and-lod-specifications-for-metahumans), closest level:** head 24,000 and body 30,500 vertices, 713 head joints, 669 face shapes, 50,000 hair strands. **Epic's best level for phones:** head 2,500 and body 1,507 vertices, 283 head joints, no face shapes, 2K textures and hair cards.
- **[*God of War*, PS4](https://blog.playstation.com/2019/12/16/the-polygonal-evolution-of-5-iconic-playstation-characters/):** Kratos has 80,000 polygons, 32,000 of them in the face.

**Our starting budgets**, not measured. We propose them in place of the character rows in [graphics.md](graphics.md#characters-and-props), which were set for a stylised look.

| Level | Used at | Triangles, with hair and clothes | Clip bones + helpers | Face shapes | Desktop | Phone |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | Talking, under 2 m | 80,000 | 53 + 77 | 57, plus correctives | 2 | 0 |
| 1 | Under 6 m | 25,000 | 53 + 37 | 25 | 6 | 1 |
| 2 | Under 20 m | 8,000 | 53 + 1 | 0, jaw bone | 24 | 4 |
| 3 | Under 60 m | 2,500 | 23 + 0 | 0 | 60 | 12 |
| 4 | Beyond | 600 | 15 + 0 | 0 | 100 | 24 |

That is about 712,000 triangles on desktop and 101,000 on phones before shadows, which should use level 2 or lower.

**One skeleton for everyone.** No clip may contain a bone outside the [64 in motion.md](motion.md#the-skeleton). Eleven of those 64 are helpers, so clips store the other 53. **Helpers** are the twist, corrective and face joints. The engine or the face drives them on top of the clip, and lower levels drop them. The helper numbers are ceilings. Level 2 keeps the jaw. Level 3 also drops the 30 finger bones, and level 4 merges more.

**Textures:** a 2K face map is enough. It gives about 4,500 texels per metre, and a face 1 m away at 1440p needs 1,544. Finer detail comes from a small tiling pore map. A full set of four 2K maps for the head and four for the body takes about 42 MB in BC7, so only the nearest few people can hold one.

## Not verified

- **Frame time, on any machine.** Nothing here has run in LeptosKit, on the web or on a phone.
- **MetaHuman, Character Creator, Daz and the paid scans** were judged from their pages. We installed and bought none of them, so their children, teeth and GLB export are untested.
- **Women, elders, the girl, and hands holding things.** We built one adult man. His face averages come from one study of 452 Nigerians. The child measurements were our estimates.
- **Triangle counts for recent Rockstar and Naughty Dog games.** We found only forum figures and left them out.
- **[Inter-X](https://github.com/liangxuy/Inter-X)**, whose licence file is missing.
