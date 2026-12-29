"""Material conventions shared by the renderer and the glTF exporter."""

SPECULAR = {"dry": 0.034, "wet": 0.65}
WET_ROUGHNESS = 0.258
WET_COLOUR = [0.77, 0.72, 0.65]
GROUND_RESPONSE = {"specular": SPECULAR, "wet_roughness": WET_ROUGHNESS, "wet_colour": WET_COLOUR}
TRANSLUCENCY = {"spent leaves": 0.12, "dried palm": 0.395, "dry litter": 0.16, "wax leaf": 0.65, "backlit leaves": 0.42}
SPECULAR_EXTENSION = "KHR_materials_specular"


def specular_factor(mat):
    """Weight of the Principled lobe in the Cycles surface mix."""
    if "ground" in mat.get("extras", {}):
        return SPECULAR["dry"]
    return 1 - TRANSLUCENCY.get(mat["name"].removesuffix(" movable").removesuffix(" PBR"), 0)


def specular(doc):
    for mat in doc["materials"]:
        strength = specular_factor(mat)
        if strength < 1:
            mat.setdefault("extensions", {})[SPECULAR_EXTENSION] = {"specularFactor": strength}
    doc["extensionsUsed"] = sorted({*doc.get("extensionsUsed", []), SPECULAR_EXTENSION})
