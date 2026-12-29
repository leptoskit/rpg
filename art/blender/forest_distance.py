"""Orthographic albedo impostors. Each tree has a rooted, two-triangle card."""

import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).parent))
import kit
from forest import Plant, materials, uv
from forest_look import load, shot, studio


def distance(out):
    scene = studio()
    scene.view_settings.view_transform = "Standard"
    scene.camera.data.type = "ORTHO"
    scene.camera.data.ortho_scale = 1024
    scene.camera.data.clip_end = 2000
    views = {}
    for i, name in enumerate(
        ["ceiba", "iroko", "fork", "mangrove", "oil", "young", "plantain"]
    ):
        (obj,) = load(out, name + "_lod0")
        for mat in obj.data.materials:
            links = mat.node_tree.links
            shader = mat.node_tree.nodes["Principled BSDF"]
            base = shader.inputs["Base Color"]
            links.new(base.links[0].from_socket, shader.inputs["Emission Color"])
            links.remove(base.links[0])
            base.default_value = (0, 0, 0, 1)
            shader.inputs["Specular IOR Level"].default_value = 0
            shader.inputs["Emission Strength"].default_value = 1
        width = max(abs(v[0]) for v in obj.bound_box) * 2
        height = max(v[2] for v in obj.bound_box)
        x, y = 256 * (i % 4), 512 * (i // 4)
        obj.scale = (236 / width, 1, 482 / height)
        obj.location = (x + 128, 0, y + 16)
        views[name] = (
            (x + 5, y + 16, x + 251, y + 505),
            width * 123 / 236,
            height * 489 / 482,
        )
    shot(scene, out / "distance.png", (512, -500, 512), (512, 0, 512), 45, 1024, 1024)
    kit.reset()
    mats = materials(out)
    mat = mats[1]
    mat.name = "Distant canopy"
    for node in mat.node_tree.nodes:
        if node.type == "TEX_IMAGE":
            node.image = bpy.data.images.load(str(out / "distance.png"))
    for name, (box, r, h) in views.items():
        card = Plant()
        corners = [(0, 0), (1, 0), (1, 1), (0, 1)]
        ids = [
            card.vertex(
                ((u * 2 - 1) * r, 0, v * h),
                (0.99, 0.99, 0.99),
                0.08 * v,
                0.35,
                (0, -1, 0),
            )
            for u, v in corners
        ]
        card.face(ids, [uv(box, u, v) for u, v in corners], True)
        obj = card.build(name + "_lod3", mats)
        kit.export(obj, str(out / (obj.name + ".glb")))


if __name__ == "__main__":
    distance(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
