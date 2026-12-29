# Art scripts

Models are written as code, in Blender's Python. These scripts write to `out/`, and no model or texture is committed.

**The goal is photoreal**, and the scripts below were not written for it. Use them for what still holds, and replace the rest:

| Scripts | Keep | Replace |
| --- | --- | --- |
| `village.py` and `home.py` | Layouts, room and door sizes, the kit's half-metre grid, how parts join | Shapes that are rounder, thicker or more bent than a real house. Every surface. |
| `surfaces.py`, `painted_wall.py`, `pot.py`, `dress.py` | What is painted on the wall, the strip layout, the wet versions, the baking code | Colour, height and roughness made from noise. Start from scanned materials. |
| `shed.py`, `board.py`, `landing.py`, `craft.py` | Everything in [What a rebuild must keep](../docs/places.md#what-a-rebuild-must-keep), the named nodes, the family marks and the ground's `wet` channels | Shapes, every surface, and what the old budgets forced, listed on the same page |
| `forest*.py` | Species, sizes, spacing, wind channels, the shy leaf's movement | Leaves, bark and triangle counts |
| `goat*.py`, `quadruped.py` | Rig, gaits, clips and checks | Body shape, face and coat |
| `scene.py`, `places.py` | **The sky, which the owner likes**, the cameras, the haze and the map | The yard, the forest balls, the grey figures and the flat water. They render in EEVEE, so their pictures pass no gate until they can use Cycles. |
| `house.py` | Nothing but the example of a pipeline | The design |
| `kit.py`, `shapes.py`, `gpu_textures.py` | All of it | — |

How to judge a picture is in the [art direction](../docs/art-direction.md#draw-the-target-then-match-it).

| Script | Makes |
| --- | --- |
| `village_home.py` | Everything for the family home, from nothing to one contact sheet, in about two minutes |
| `blender/surfaces.py` | The village's two shared 2048 sheets, `earth` and `palm`, and the tint and roughness that make each one wet |
| `blender/painted_wall.py` | The family's painted wall in its two states |
| `blender/village.py` | The kit of house parts, and `House`, which joins them |
| `blender/home.py` | The family home, a second house and the kit laid out, at four levels of detail |
| `blender/scene.py` | Pictures of them with a sun, a sky, a yard and two people for scale |
| `village_places.py` | Everything for the Meeting Shed and the Landing, to one contact sheet each. The pictures need the home and the forest built first |
| `blender/craft.py` | The third shared 2048 sheet, `craft`: hull wood, carved posts, nets, the fish trap, creek mud |
| `blender/shed.py` | The Meeting Shed, at four levels of detail |
| `blender/board.py` | The board game: a 1024 texture set, named pits and 48 loose seeds |
| `blender/landing.py` | The Landing: ground, shelter, five canoes, trap, racks and nets, at four levels |
| `blender/places.py` | Pictures of both, standing in the whole village |
| `blender/house.py` | A round earthen house with bundled thatch, two levels of detail, one 2048 texture set |
| `blender/pot.py` | A coiled clay pot with a painted band, one 1024 texture set |
| `blender/cannon.py` | The plain shape of a ship's gun, as input for `dress.py` |
| `blender/dress.py` | Worn iron and oiled wood, baked on to a plain hard-edged model |
| `blender/look.py` | A picture of a GLB, framed like LeptosKit's `render_model` example |
| `blender/kit.py`, `blender/shapes.py` | Shared code: noise, patches, baking, export |
| `gpu_textures.py` | BC7 or ASTC textures that LeptosKit accepts |

```bash
python3 art/village_places.py out/art --draft        # after the home and the forest
python3 art/village_home.py out/art/home --draft    # needs ImageMagick for the sheet; see the skill for the engine's pictures
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 \
    --python art/blender/house.py -- out/house
```

Tested with Blender 5.1.1. The commands from here to a picture in the engine are in the [modelling-pipeline skill](../.agents/skills/modelling-pipeline/SKILL.md).

`house.py` makes a round house, which is the wrong shape for this coast, where rectangular, mud-plastered, palm-thatched houses are common.
