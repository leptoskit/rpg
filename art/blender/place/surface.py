"""Material conventions shared by the renderer and the glTF exporter."""

import math

SPECULAR = {"dry": 0.034, "wet": 0.65}
WET_ROUGHNESS = 0.258
WET_COLOUR = [0.55, 0.61, 0.64]
GROUND_RESPONSE = {"specular": SPECULAR, "wet_roughness": WET_ROUGHNESS, "wet_colour": WET_COLOUR}
TRANSLUCENCY = {
    "spent leaves": 0.12,
    "dried palm": 0.395,
    "dry litter": 0.16,
    "wax leaf": 0.65,
    "gable leaves": 0.65,
    "creek leaves": 0.42,
    "backlit leaves": 0.42,
    "palm leaflets": 0.42,
    "tree profiles": 0.4,
    "creek crowns": 0.4,
    "broad leaves": 0.46,
}
CUTOUTS = ("backlit leaves", "tree profiles", "creek crowns", "spent leaves")
# A leaf whose two sides are two sheets, back to back. Each is drawn from its own side only.
ONE_SIDED = ("palm leaflets",)
LEAVES = (*CUTOUTS, *ONE_SIDED, "broad leaves", "gable leaves", "creek leaves", "dried palm", "wax leaf")
DIFFUSE_TRANSMISSION = "KHR_materials_diffuse_transmission"
SPECULAR_EXTENSION = "KHR_materials_specular"


def specular_factor(mat):
    """Weight of the Principled lobe in the Cycles surface mix."""
    if "ground" in mat.get("extras", {}) or mat["name"] == "inland clay PBR":
        return SPECULAR["dry"]
    return 1 - TRANSLUCENCY.get(mat["name"].removesuffix(" movable").removesuffix(" PBR"), 0)


def specular(doc):
    for mat in doc["materials"]:
        strength = specular_factor(mat)
        if strength < 1:
            mat.setdefault("extensions", {})[SPECULAR_EXTENSION] = {"specularFactor": strength}
    doc["extensionsUsed"] = sorted({*doc.get("extensionsUsed", []), SPECULAR_EXTENSION})


def normal_scales(doc):
    """glTF defaults an omitted scale to one, only when a map is bound."""
    return {m["name"]: m["normalTexture"].get("scale", 1) for m in doc["materials"] if "normalTexture" in m}


def check_normal_scales(doc, expected):
    actual = normal_scales(doc)
    for name, scale in expected.items():
        if name not in actual or not math.isclose(actual[name], scale, abs_tol=1e-6):
            raise ValueError(f"Wrong normal scale on {name}: expected {scale:g}, got {actual.get(name)}")


def leaf_transmission(doc):
    """Both faces share the leaf scan. Remap again after gltfpack rewrites texture IDs."""
    for mat in doc["materials"]:
        name = mat["name"].removesuffix(" PBR")
        if name not in LEAVES:
            continue
        # A vertex-coloured leaf has no pigment map to bind.
        pigment = mat.get("pbrMetallicRoughness", {}).get("baseColorTexture")
        transmission = {"diffuseTransmissionFactor": TRANSLUCENCY[name]}
        if pigment is not None:
            transmission["diffuseTransmissionColorTexture"] = pigment.copy()
        mat.setdefault("extensions", {})[DIFFUSE_TRANSMISSION] = transmission
        doc["extensionsUsed"] = sorted({*doc.get("extensionsUsed", []), DIFFUSE_TRANSMISSION})
