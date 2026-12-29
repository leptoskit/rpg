"""Project each full tree into eight sets of unlit material channels in Cycles."""

import math
import sys
from pathlib import Path

import bpy
import numpy as np
import OpenImageIO as oiio
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]
from woodland import atlas, broadleaf
from woodland.views import BUSH, FAR, TREES


def tree(folder, model):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if model == FAR:
        name = model.source
        source = folder / "sources" / name
        bpy.ops.import_scene.gltf(filepath=str(source / f"{name}_1k.gltf"))
    else:
        broadleaf.build(folder, model != BUSH)
    for mat in bpy.data.materials:
        if not mat.users or mat.node_tree is None:
            continue
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
        diffuse = nodes.new("ShaderNodeBsdfDiffuse")
        for key, other in [("Base Color", "Color"), ("Normal", "Normal")]:
            if shader.inputs[key].is_linked:
                links.new(shader.inputs[key].links[0].from_socket, diffuse.inputs[other])
        result = diffuse.outputs[0]
        if model == FAR and "leaves" in mat.name:
            texture = nodes.new("ShaderNodeTexImage")
            texture.image = bpy.data.images.load(str(source / f"{name}_leaves_alpha_1k.png"))
            texture.image.colorspace_settings.name = "Non-Color"
            clip = nodes.new("ShaderNodeMath")
            clip.operation = "ROUND"
            links.new(texture.outputs[0], clip.inputs[0])
            mix = nodes.new("ShaderNodeMixShader")
            links.new(clip.outputs[0], mix.inputs[0])
            links.new(nodes.new("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1])
            links.new(result, mix.inputs[2])
            result = mix.outputs[0]
        links.new(result, nodes["Material Output"].inputs["Surface"])
    s = bpy.context.scene
    bpy.context.view_layer.update()
    s.render.engine = "CYCLES"
    s.render.film_transparent = True
    s.cycles.max_bounces = 0
    s.cycles.transparent_max_bounces = 32
    s.cycles.use_denoising = False
    s.cycles.samples = 8
    s.render.use_persistent_data = True
    s.render.resolution_percentage = 100
    s.render.resolution_x, s.render.resolution_y = model.width_px, model.height_px
    s.render.image_settings.media_type = "MULTI_LAYER_IMAGE"
    s.render.image_settings.file_format = "OPEN_EXR_MULTILAYER"
    s.render.image_settings.color_depth = "16"
    layer = s.view_layers[0]
    layer.use_pass_ambient_occlusion = True
    layer.use_pass_normal = True
    layer.use_pass_diffuse_color = True
    s.world = bpy.data.worlds.new("Occlusion")
    s.world.color = (0, 0, 0)
    s.world.light_settings.distance = 0.25
    bpy.ops.object.camera_add()
    s.camera = bpy.context.object
    s.camera.data.type = "ORTHO"
    return s


def shoot(folder, model):
    scene = tree(folder, model)
    cam = scene.camera
    w, h = scene.render.resolution_x, scene.render.resolution_y
    centre = Vector(model.centre)
    name = model.source
    cam.data.ortho_scale = model.height * max(1, w / h)
    for i in range(model.count):
        a = math.tau * i / 8
        toward = Vector((math.sin(a), -math.cos(a), 0))
        cam.location = centre + toward * 10
        cam.rotation_euler = (-toward).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(folder / f"{name}_{i}.exr")
        bpy.ops.render.render(write_still=True)
        image = oiio.ImageBuf(scene.render.filepath)
        alpha = image.get_pixels(oiio.FLOAT)[..., 3]
        y, x = np.nonzero(alpha > 0.1)
        margin = min(x.min(), w - 1 - x.max(), y.min(), h - 1 - y.max())
        print(name, i, "margin", margin, flush=True)
        if margin < 3:
            raise ValueError(f"Clipped silhouette on {name} view {i}")


def bake(folder):
    for model in TREES:
        shoot(folder, model)
    atlas.build(folder)


if __name__ == "__main__":
    bake(Path(sys.argv[-1]))
