"""Use the Landing's sky and haze. Render the joint review in its native frame."""

import json
import math
import os
import shutil

import bpy
import gpu_textures
import numpy as np
import track
from mathutils import Matrix, Vector
from place import camera, sheets
from survey import CAMERAS, HEIGHT, ORIGIN, gltf, local

OFFSET = Vector((*track.ORIGIN, 0)) - Vector(ORIGIN) - Vector((0, 0, HEIGHT))
TO_HOME = Matrix.Translation(OFFSET) @ Matrix.Rotation(-track.ANGLE, 4, "Z")


def light(folder):
    source = json.loads((folder / "shared/look.json").read_text())
    data = {k: source[k] for k in ("sky", "sun", "exposure_ev", "look", "view_transform")}
    x, z, south = data["sun"]["direction_to_sun"]
    x, y = track.ROTATION @ [x, -south]
    azimuth = math.degrees(math.atan2(x, y)) % 360
    if abs(azimuth - 247) > 0.001 or abs(math.degrees(math.asin(z)) - 5) > 0.001:
        raise ValueError("Expected Landing sunset at bearing 247 and elevation 5")
    data["sun"]["direction_to_sun"] = [x, z, -y]
    data["ev100"] = round(math.log2(2170 / 1.2) - data["exposure_ev"], 2)
    print("Home sun", azimuth, "EV", data["ev100"], "shadow", (-x / z, -y / z))
    return data


def prepare(folder, out):
    """Re-index longitude, keeping the Landing panorama's linear radiance."""
    import OpenImageIO as oiio

    data = light(folder)
    file = data["sky"]["file"]
    sky = oiio.ImageBuf(str(folder / "shared" / file)).get_pixels(oiio.FLOAT)
    turn = round(track.ANGLE / math.tau * sky.shape[1])
    rotated = oiio.ImageBuf(np.ascontiguousarray(np.roll(sky, turn, axis=1)))
    if not rotated.write(str(out / file), oiio.HALF):
        raise RuntimeError(rotated.geterror())
    shutil.copyfile(folder / "home_join.json", out / "home_join.json")


def approach(folder, out):
    """One review copy. Both renderers see precisely the same track and occluders."""
    dest = out / "approach"
    dest.mkdir(exist_ok=True)
    doc, binary = gpu_textures.read(folder / "landing_lod0.glb")
    hidden = 0
    for node in doc["nodes"]:
        if node.get("extras", {}).get("home_preview"):
            del node["mesh"]
            hidden += 1
    if hidden != 7:
        raise ValueError(f"Expected seven preview meshes, got {hidden}")
    # Separate embedded images without re-encoding. Keep the review GLB under 128 MB.
    views = doc["bufferViews"]
    removed = set()
    for i, image in enumerate(doc["images"]):
        index = image.pop("bufferView")
        removed.add(index)
        view = views[index]
        start = view.get("byteOffset", 0)
        suffix = {"image/png": "png", "image/jpeg": "jpg"}[image["mimeType"]]
        image["uri"] = f"texture_{i}.{suffix}"
        (dest / image["uri"]).write_bytes(binary[start : start + view["byteLength"]])
    data = bytearray()
    mapping = {}
    for index, view in enumerate(views):
        if index in removed:
            continue
        mapping[index] = len(mapping)
        start = view.get("byteOffset", 0)
        data.extend(bytes(-len(data) % 4))
        view["byteOffset"] = len(data)
        data.extend(binary[start : start + view["byteLength"]])
    doc["bufferViews"] = [views[i] for i in mapping]
    for accessor in doc["accessors"]:
        accessor["bufferView"] = mapping[accessor["bufferView"]]
    doc["buffers"][0]["byteLength"] = len(data)
    gpu_textures.write(dest / "track.glb", doc, bytes(data))
    ground = json.loads((folder / "ground.json").read_text())
    for path in [
        ground["mask"],
        *(f"{m}_{role}.png" for m in ground["layers"] for role in ("colour", "normal", "surface")),
    ]:
        shutil.copyfile(folder / path, dest / path)
    print("Landing approach", hidden, "hidden", (dest / "track.glb").stat().st_size, "bytes")


def write(out, model, args):
    data = light(args.landing)
    data.update(
        model=model,
        cameras={
            k: {"eye": gltf(a), "target": gltf(b), "fov_degrees": f, "target_image": f"target_home_{k}.png"}
            for k, (a, b, f) in CAMERAS.items()
        },
    )
    if args.action == "stick":
        data["cameras"] = {"stick": {"eye": [0, 10, 1.2], "target": [0, 0, 0], "fov_degrees": 28}}
        data["local_exposure"] = False
    elif model != "home_grey.glb":
        data["terrain"] = "ground.json"
        data["placement"] = "placement.json"
        for name, cam in data["cameras"].items():
            cam["cycles_image"] = f"cycles_{name}.png"
        if args.review:
            offset = Vector((*track.ORIGIN, 0)) - Vector((0, 0, HEIGHT))
            data["figures"] = [
                {
                    "model": "approach/track.glb",
                    "at": "walls",
                    "turn_degrees": -math.degrees(track.ANGLE),
                    "offset": [offset.x, offset.z, -offset.y],
                }
            ]
    (out / "look.json").write_text(json.dumps(data, indent=2) + "\n")


def render(out, args):
    import frame
    from place import local_exposure

    to_landing = TO_HOME.inverted()
    for o in list(bpy.context.scene.objects):
        if not o.parent:
            o.matrix_world = to_landing @ o.matrix_world
    if args.review:
        bpy.ops.import_scene.gltf(filepath=str(out / "approach/track.glb"), import_pack_images=False)
    s = frame.setup(args.gpu)
    s.cycles.transparent_max_bounces = 48
    if args.action == "stick":
        camera.shoot(
            s,
            out / "cycles_stick_plain.png",
            args.width,
            args.samples,
            to_landing @ Vector((0, -1.2, 10)),
            to_landing.to_3x3() @ Vector((0, 1.2, -10)),
            28,
        )
        sheets.label(out / "cycles_stick_plain.png", out / "cycles_stick.png", "CYCLES  /  NORTH UP", args.width)
        return
    os.environ["RPG_SAVE_EXR"] = "1"
    for name in args.views:
        eye, at, fov = CAMERAS[name]
        raw = out / f"cycles_{name}_plain.png"
        camera.shoot(
            s,
            raw,
            args.width,
            args.samples,
            to_landing @ Vector(local(eye)),
            to_landing.to_3x3() @ (Vector(at) - Vector(eye)),
            fov,
        )
        local_exposure.compare(raw.with_suffix(".exr"), out / "look.json", out)
        image = out / f"{raw.stem}_after.png"
        sheets.label(image, out / f"cycles_{name}.png", f"CYCLES    /    HOME    /    {name.upper()}", args.width)
        sheets.magick(
            out / f"target_home_{name}.png", out / f"cycles_{name}.png", "+append", out / f"cycles_{name}_sheet.png"
        )


def stick(out, args):
    import scene
    from place.geometry import Batch

    prepare(args.landing, out)
    mat = scene.flat("chalk", (0.45,) * 3)
    b = Batch()
    b.grid([[[-7, -4, 0], [7, -4, 0]], [[-7, 4, 0], [7, 4, 0]]], 1)
    b.make("flat", mat)
    b = Batch()
    b.tube([[-2.4, -1, 0], [-2.4, -1, 0.46]], 0.075, 1, 24)
    b.make("stick", scene.flat("stick", (0.024,) * 3))
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=str(out / "stick.glb"), export_format="GLB", export_animations=False)
    write(out, "stick.glb", args)
    render(out, args)
