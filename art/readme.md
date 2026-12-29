# Art scripts

Models are written as code, in Blender's Python. These scripts write to `out/`, and no model or texture is committed.

| Script | Makes |
| --- | --- |
| `blender/house.py` | A round earthen house with bundled thatch, two levels of detail, one 2048 texture set |
| `blender/pot.py` | A coiled clay pot with a painted band, one 1024 texture set |
| `blender/cannon.py` | The plain shape of a ship's gun, as input for `dress.py` |
| `blender/dress.py` | Worn iron and oiled wood, baked on to a plain hard-edged model |
| `blender/look.py` | A picture of a GLB, framed like LeptosKit's `render_model` example |
| `blender/boy.py` | The boy: four levels of detail, two texture sets, 72 bones, 24 face shapes and his clips |
| `blender/street.py` | Pictures of a character in the village sun, at noon or golden hour |
| `blender/sheet.py` | A contact sheet of a character, and the frames of a walk to loop |
| `blender/person.py` | Shared by every character: from a sculpted body and clothes to a GLB |
| `blender/human.py`, `mesh.py`, `glb.py` | Shared: reading the base body, reducing and unwrapping, writing the file |
| `blender/skeleton.py`, `face.py`, `clips.py`, `moves.py` | Shared: bones, face shapes, posing tools, and the clips themselves |
| `blender/paint.py`, `wrap.py`, `drape.py` | Shared: skin and cotton, the shape of a wrap, and how it hangs and swings |
| `fetch.py`, `sources.toml` | Downloads the CC0 files the characters start from, and checks each one |
| `blender/kit.py`, `blender/shapes.py` | Shared code: noise, patches, baking, export |
| `gpu_textures.py` | BC7 or ASTC textures that LeptosKit accepts |

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 \
    --python art/blender/house.py -- out/house
```

Tested with Blender 5.1.1. The commands from here to a picture in the engine are in the [modelling-pipeline skill](../.agents/skills/modelling-pipeline/SKILL.md).

How characters are built, and how to make the next one, is in [docs/characters.md](../docs/characters.md).

The house was modelled before the village was set on the Nigerian coast, where rectangular, mud-plastered, palm-thatched houses are common. It proves the pipeline. It is not a design for the village.
