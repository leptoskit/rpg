# Art scripts

Models are written as code, in Blender's Python. These scripts write to `out/`, and no model or texture is committed.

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

The round house was modelled before the village was set on the Nigerian coast, where rectangular, mud-plastered, palm-thatched houses are common. It proves the pipeline. It is not a design for the village.
