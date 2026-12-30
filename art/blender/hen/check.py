"""Read the exported actions back and check them against Home's surveyed ridge."""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from steps import FRAMES, GAITS, LAND, travel


def check_actions(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    bpy.ops.import_scene.gltf(filepath=str(path))
    rig = next(o for o in scene.objects if o.type == "ARMATURE")
    rig.animation_data.use_nla = False
    mesh = next(o for o in scene.objects if o.type == "MESH" and o.find_armature() == rig)
    beak = max(mesh.data.vertices, key=lambda v: (mesh.matrix_world @ v.co).x).index
    heights = []
    planted, holds = [], []
    for clip, last in FRAMES.items():
        action = bpy.data.actions[clip]
        if tuple(action.frame_range) != (0, last):
            raise ValueError((clip, action.frame_range))
        rig.animation_data.action = action
        previous = {}
        for frame in range(last + 1):
            scene.frame_set(frame)
            if clip == "peck":
                bird = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
                heights.append(1000 * (bird.matrix_world @ bird.data.vertices[beak].co).z)
            for bone in ("toes.L", "toes.R", "head"):
                point = (rig.matrix_world @ rig.pose.bones[bone].head) * 1000
                point.x += travel(clip, frame)
                if clip in GAITS:
                    span, _, stance, _ = GAITS[clip]
                    phase = (frame + (span // 2 if bone.endswith(".R") else 0)) % span
                    lock = phase % (span // 2) <= span // 3 if bone == "head" else phase <= stance
                    start = frame % (span // 2) == 0 if bone == "head" else phase == 0
                else:
                    lock = bone != "head" and (clip != "flap_up" or frame >= LAND)
                    start = clip == "flap_up" and frame == LAND
                if not lock or start or bone not in previous:
                    previous[bone] = point
                else:
                    (holds if bone == "head" else planted).append((point - previous[bone]).length)
    print(
        f"{path.name} | {len(planted)} planted samples, max drift {max(planted):.4f} mm | "
        f"{len(holds)} gaze samples, max drift {max(holds):.4f} mm"
    )
    print(f"Peck | bill {heights[0]:.1f} to {min(heights):.1f} to {heights[-1]:.1f} mm")
    if min(heights[0], heights[-1]) < 300 or not -1 <= min(heights) <= 5:
        raise ValueError("Bill must reach the ground and return")
    if max(planted + holds) > 0.25:
        raise ValueError("Planted foot or fixed head moved")

    # Locate the underside of each digit in bind space, then read
    # those same vertices on the exported, deformed mesh at rest on the roof.
    rig.animation_data.action = bpy.data.actions["settle"]
    scene.frame_set(18)
    evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    soles = []
    for side, sign in ((".L", 1), (".R", -1)):
        group = mesh.vertex_groups["toes" + side].index
        vertices = [v for v in mesh.data.vertices if any(g.group == group for g in v.groups)]
        for dx, dy in (
            (0.032, 0),
            (0.067 * 0.64, 0),
            (0.047 * 0.64, 0.029 * 0.64),
            (0.041 * 0.64, -0.031 * 0.64),
            (-0.027 * 0.64, 0.004 * 0.64),
        ):
            target = Vector((0.020 + dx, sign * (0.048 + dy), 0))
            v = min(vertices, key=lambda v: ((mesh.matrix_world @ v.co) - target).length)
            soles.append(evaluated.matrix_world @ evaluated.data.vertices[v.index].co)
    return soles


def perches(home, soles):

    bpy.ops.wm.read_factory_settings(use_empty=True)
    roof = json.loads((home / "roof_edge.json").read_text())
    bpy.ops.import_scene.gltf(filepath=str(home / "roof_edge.glb"))
    ridge = bpy.data.objects["ridge"]
    tree = BVHTree.FromPolygons(
        [ridge.matrix_world @ v.co for v in ridge.data.vertices],
        [p.vertices[:] for p in ridge.data.polygons],
        all_triangles=True,
    )

    def top(x, y):
        point = tree.ray_cast((x, y, 2), (0, 0, -1))[0]
        if point is None:
            raise ValueError((x, y))
        return point.z

    error = max(abs(top(x, 0) - z) for side in ("east", "west") for x, z in roof[side]["sample_x_z"])
    if error > 0.00001:
        raise ValueError("Roof samples do not match the model")
    print(f"Ridge | 12 survey rays | worst error {1000 * error:.4f} mm")
    # Local +X faces north. Find two stretches of the binding where
    # the toe pads and the three forward digits all rest on the straw.
    places = []
    for centre in (0, 0.75):
        options = []
        for i in range(-24, 25):
            y = centre + i * 0.005
            for j in range(-5, 6):
                x = j * 0.003
                levels = [top(x - point.y, y + point.x) - point.z for point in soles]
                pads = levels[::5]
                tips = levels[1:5] + levels[6:]
                z = sum(pads) / 2
                options.append((abs(pads[0] - pads[1]) + max(abs(t - z) for t in tips), x, y, z, pads, tips))
        _, x, y, z, pads, tips = min(options)
        print(
            f"Perch {x:.3f}, {y:.3f}, {z:.5f} | pad error {500 * abs(pads[0] - pads[1]):.2f} mm | "
            f"toe error {1000 * max(abs(t - z) for t in tips):.2f} mm"
        )
        if max(abs(t - z) for t in pads + tips) > 0.003:
            raise ValueError("Foot misses the binding by more than 3 mm")
        places.append([x, y, z])
    return places


if __name__ == "__main__":
    folder, home = map(Path, sys.argv[-2:])
    soles = check_actions(folder / "brown_hen.glb")
    grey = check_actions(folder / "grey_hen.glb")
    if any((a - b).length > 1e-6 for a, b in zip(soles, grey, strict=True)):
        raise ValueError("Coats disagree about foot positions")
    (folder / "perches.json").write_text(json.dumps(perches(home, soles), indent=2) + "\n")
