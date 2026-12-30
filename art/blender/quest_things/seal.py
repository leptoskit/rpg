"""Verify the in-game rest poses before publishing the two sets of grips."""

import hashlib
import json

import gpu_textures
from place import sources


def skeleton(path):
    doc, data = gpu_textures.read(path)
    (skin,) = doc["skins"]
    joints = skin["joints"]
    parents = {child: i for i, node in enumerate(doc["nodes"]) for child in node.get("children", [])}
    ids = set(joints)
    for i in joints:
        while i in parents:
            i = parents[i]
            ids.add(i)
    fields = ("name", "translation", "rotation", "scale", "matrix")
    rest = {i: (parents.get(i), [doc["nodes"][i].get(k) for k in fields]) for i in ids}
    a = doc["accessors"][skin["inverseBindMatrices"]]
    view = doc["bufferViews"][a["bufferView"]]
    if (
        a["count"] != len(joints)
        or a["type"] != "MAT4"
        or a["componentType"] != 5126
        or "sparse" in a
        or "extensions" in view
        or view.get("byteStride", 64) != 64
    ):
        raise ValueError(f"Expected one uncompressed inverse bind matrix per joint in {path.name}")
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    matrices = data[start : start + 64 * len(joints)]
    if len(matrices) != len(joints) * 64:
        raise ValueError(f"Truncated bind pose in {path.name}")
    return joints, rest, matrices


def publish(art, base):
    if (base / "locked.sha256").exists():
        raise FileExistsError("Quest package is already sealed")
    desktop, web = (base / v for v in ("desktop", "web"))
    files = sorted(desktop.iterdir()) + sorted(web.iterdir())
    grips = json.loads((desktop / "quest_things.json").read_text())["grips"]
    if json.loads((web / "quest_things.json").read_text())["grips"] != grips:
        raise ValueError("Web and desktop grips disagree")
    models = {}
    for who, hand in grips.items():
        source = art / hand["model"]
        if hashlib.sha256(source.read_bytes()).hexdigest() != hand["sha256"]:
            raise ValueError(f"Rebuild {who}'s grip against the updated source")
        model = art / "people-skin" / who / f"{who}_L0.glb"
        rig = skeleton(model)
        if rig != skeleton(source):
            raise ValueError(f"The new {who} rig needs a fresh grip fit")
        models[who] = {
            "model": model.relative_to(art).as_posix(),
            "sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
            "source_sha256": hand["sha256"],
            "joints": len(rig[0]),
            "inverse_bind_sha256": hashlib.sha256(rig[2]).hexdigest(),
        }
    rigs = base / "people_skin.json"
    rigs.write_text(json.dumps(models, indent=2) + "\n")
    sources.seal(base, files + [rigs], shared=False, web=False)
