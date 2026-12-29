"""A fixed portrait setup. Offsets are measured on the 1672 x 941 turnaround."""

import math
import subprocess
import time

import bpy
from mathutils import Vector


def new(samples):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.max_bounces = 5
    pr = bpy.context.preferences.addons["cycles"].preferences
    pr.refresh_devices()
    if any(d.type == "METAL" for d in pr.devices):
        pr.compute_device_type = "METAL"
        for d in pr.devices:
            d.use = d.type == "METAL"
        sc.cycles.device = "GPU"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = 0.95
    w = bpy.data.worlds.new("Overcast")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.55, 0.54, 0.56, 1)
    bg.inputs[1].default_value = 0.21
    ray = w.node_tree.nodes.new("ShaderNodeLightPath")
    mix = w.node_tree.nodes.new("ShaderNodeMixRGB")
    mix.inputs[1].default_value = (0.55, 0.54, 0.56, 1)
    mix.inputs[2].default_value = (2, 2, 2.04, 1)
    w.node_tree.links.new(ray.outputs[0], mix.inputs[0])
    w.node_tree.links.new(mix.outputs[0], bg.inputs[0])
    return sc


def simple(n, c, r):
    m = bpy.data.materials.new(n)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c, 1)
    b.inputs["Roughness"].default_value = r
    return m


def aim(o, t):
    o.rotation_euler = (Vector(t) - o.location).to_track_quat("-Z", "Y").to_euler()


def area(sc, loc, e, size, t, col=(1, 1, 1)):
    l = bpy.data.lights.new("Sky opening", "AREA")
    l.energy = e
    l.size = size
    l.color = col
    o = bpy.data.objects.new(l.name, l)
    sc.collection.objects.link(o)
    o.location = loc
    aim(o, t)
    return o


def shoot(profile, sc, centre, view, px, out, light="soft"):
    x, y, w, h, angle, ex, ey, scale = profile.VIEWS[view]
    a = math.radians(angle)
    right = Vector((math.cos(a), math.sin(a), 0))
    back = Vector((math.sin(a), -math.cos(a), 0))
    target = Vector(centre) + (
        (x + w / 2 - ex) * right + Vector((0, 0, ey - y - h / 2))
    ) / (1000 * scale)
    dist = 1.32
    cam = bpy.data.cameras.new(view)
    cam.lens = dist * 36 * scale * 1000 / w
    cam.sensor_fit = "HORIZONTAL"
    co = bpy.data.objects.new(view, cam)
    sc.collection.objects.link(co)
    co.location = target + back * dist
    aim(co, target)
    detail = view in getattr(profile, "DETAIL_VIEWS", ())
    if (
        detail
        or view + "_axes" in sc
        or view
        in (
            "front",
            "three",
            "side",
            "eyes",
            "mouth",
            "landing",
            "lid",
            "cheek",
            "lip",
        )
    ):
        from mathutils import Matrix

        key = view if view + "_axes" in sc else "front"
        axes = Matrix(sc[key + "_axes"])
        scale, ex, ey = sc[key + "_camera"]
        right = axes.col[0]
        back = axes.col[2]
        co.rotation_euler = axes.to_euler()
        target = Vector(centre)
        co.location = target + back * dist * sc.get("portrait_scale", 1.0)
        cam.lens = dist * 36 * scale * 1000 / w
        cam.shift_x = (x + w / 2 - ex) / w
        cam.shift_y = (ey - y - h / 2) / w
    if view in ("hand", "palm"):
        target = Vector(sc["hand_centre"])
        back = Vector(sc["hand_axis"]) * (1 if view == "hand" else -1)
        back = (back + Vector((0.08, -0.13, 0.04))).normalized()
        co.location = target + back * 0.76
        aim(co, target)
        right = co.rotation_euler.to_matrix().col[0]
        cam.lens = 36 * 0.76 / 0.267
    sc.camera = co
    soft = area(
        sc,
        target + back * 1.1 - right * 1.02 + Vector((0, 0, 1.38)),
        36,
        1.3,
        target,
        (1, 0.97, 0.93),
    )
    sun = None
    bounce = None
    fill = None
    sc.view_settings.exposure = 0.95
    if light == "soft":
        sc.view_settings.exposure = 1.32
        soft.data.size = 2.12
        soft.data.energy = 42
        soft.location = target + 1.15 * back - 0.7 * right + Vector((0, 0, 1.2))
        aim(soft, target)
        if (detail or view in ("front", "three", "side", "eyes", "lip")) and hasattr(
            profile, "turnaround_light"
        ):
            fill = profile.turnaround_light(sc, soft, target, back, right)
            bg = sc.world.node_tree.nodes["Background"].inputs[0]
            backdrop = bg.links[0].from_node.inputs[2]
            original = tuple(backdrop.default_value)
            backdrop.default_value = (1, 1, 1, 1)
        if view == "landing":
            key = bpy.data.lights.new("Creek sunset", "SUN")
            key.energy = 6.4
            key.angle = math.radians(0.75)
            key.color = (1, 0.49, 0.19)
            sun = bpy.data.objects.new(key.name, key)
            sc.collection.objects.link(sun)
            sun.location = target + right - 0.52 * back + Vector((0, 0, 0.16))
            aim(sun, target)
            soft.data.energy = getattr(profile, "LANDING_FILL", 12)
            soft.data.color = (0.72, 0.82, 1)
            sc.view_settings.exposure = 0.85
        # The open horizon below the overhead sky is also visible in the cornea.
        horizon = area(
            sc,
            target + 1.65 * back + Vector((0, 0, 0.39)),
            5,
            0.62,
            target,
            (0.85, 0.92, 1),
        )
        horizon.data.shape = "RECTANGLE"
        horizon.data.size_y = 0.51
        if fill:
            horizon.data.size_y = 0.19
            horizon.location.z += 0.16
            aim(horizon, target)
        if view == "shade":
            # A gap in the thatch at camera left and earth below the chin.
            # Keep the rest of the hemisphere in the shade.
            bg = sc.world.node_tree.nodes["Background"].inputs[1]
            ambient = bg.default_value
            bg.default_value = 0.116
            soft.location = target + 1.15 * back - 1.04 * right + Vector((0, 0, 1.38))
            soft.data.energy = 36
            soft.data.size = 1.86
            aim(soft, target)
            bounce = area(
                sc,
                target + 0.7 * back - Vector((0, 0, 0.94)),
                2.1,
                1.59,
                target,
                (1.0, 0.55, 0.33),
            )
            horizon.data.energy = 4.0
    if light != "soft":
        soft.location = (
            target
            + back * (1.1 if light == "key" else 0.18)
            - right * 1.1
            + Vector((0, 0, 1.55 if light == "key" else 0.46))
        )
        soft.data.size = 0.38
        soft.data.energy = 34 if light == "key" else 13
        aim(soft, target)
    sc.render.resolution_x = px
    sc.render.resolution_y = round(h * px / w)
    sc.render.resolution_percentage = 100
    sc.render.filepath = str(out)
    sc.cycles.use_denoising = detail or view not in ("lid", "cheek", "lip")
    sc.cycles.adaptive_threshold = 0.018
    start = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    print(
        "Cycles",
        view,
        px,
        sc.render.resolution_y,
        sc.cycles.device,
        round(time.perf_counter() - start, 2),
        "s",
        flush=True,
    )
    if sun:
        bpy.data.objects.remove(sun, do_unlink=True)
    if fill:
        bpy.data.objects.remove(fill, do_unlink=True)
        backdrop.default_value = original
    if bounce:
        bpy.data.objects.remove(bounce, do_unlink=True)
        bg.default_value = ambient
    if light == "soft":
        bpy.data.objects.remove(horizon, do_unlink=True)
    for item in [co, soft]:
        bpy.data.objects.remove(item, do_unlink=True)


def sheet(profile, art, stage, views, px, overlay=False):
    # Assemble the ungraded render and the original reference. No retouching.
    d = art / (profile.NAME + "-real")
    targets = getattr(profile, "TARGETS", {})
    panels = []
    for view in views:
        x, y, w, h, *_ = profile.VIEWS[view]
        target = art / "targets" / targets.get(view, profile.TURNAROUND)
        size = f"{px}x"
        if view in getattr(profile, "DETAIL_VIEWS", ()):
            # Undo the portrait's small aspect change in the same
            # turnaround coordinates used for the projection.
            size = f"{px}x{round(h * px / w)}!"
            target = art / "targets" / f"target_{profile.NAME}_face_front.png"
            x, y, w, h = profile.detail_crop(view)
        raw = d / f"cycles_{stage}_{view}.png"
        crop = [
            "(",
            str(art / "targets" / profile.WORK if view in ("hand", "palm") else target),
            "-crop",
            f"{w}x{h}+{x}+{y}",
            "+repage",
            "-resize",
            size,
            ")",
        ]

        def label(s):
            return [
                "-gravity",
                "NorthWest",
                "-fill",
                "white",
                "-undercolor",
                "#17191fee",
                "-annotate",
                "+4+5",
                f" {s} ",
            ]

        if stage.startswith("laugh") and view in ("front", "three", "mouth"):
            ref_crop = profile.LAUGH_LIPS if view == "mouth" else profile.LAUGH_FACE
            panels += [
                "(",
                str(art / "targets" / profile.LAUGH),
                "-crop",
                ref_crop,
                "+repage",
                "-resize",
                f"{px}x",
                *label("target / lips"),
                ")",
            ]
        panels += [
            "(",
            *crop,
            *label("target"),
            ")",
            "(",
            str(raw),
            *label("cycles " + stage + " / " + view),
            ")",
        ]
        if overlay:
            panels += [
                "(",
                *crop,
                str(raw),
                "-define",
                "compose:args=50",
                "-compose",
                "blend",
                "-composite",
                *label("50% overlay"),
                ")",
            ]
    subprocess.run(
        [
            "magick",
            "-font",
            "DejaVu-Sans",
            "-pointsize",
            "15",
            *panels,
            "+append",
            "-depth",
            "8",
            "-define",
            "png:compression-level=2",
            str(d / f"cycles_{stage}.png"),
        ],
        check=True,
        timeout=105,
    )


def portrait_cameras(sc, cameras, R, extra=None):
    import face
    import numpy as np

    game_to_blender = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])
    views = dict(zip(("front", "three", "side"), cameras))
    views.update(extra or {})
    for key, camera in views.items():
        sc[key + "_axes"] = (
            game_to_blender @ R @ face.rotation(*camera[:3]).T
        ).tolist()
        sc[key + "_camera"] = list(camera[3:])


def progression(profile, d):
    panels = [
        "(",
        str(d.parent / "targets" / profile.LAUGH),
        "-crop",
        profile.LAUGH_LIPS,
        "+repage",
        "-resize",
        "312x",
        "-annotate",
        "+4+5",
        "target",
        ")",
    ]
    for percent in (25, 50, 75):
        panels += [
            "(",
            str(d / f"cycles_step{percent}_mouth.png"),
            "-annotate",
            "+4+5",
            f"cycles {percent}%",
            ")",
        ]
    subprocess.run(
        [
            "magick",
            "-font",
            "DejaVu-Sans",
            "-pointsize",
            "15",
            "-gravity",
            "NorthWest",
            "-fill",
            "white",
            "-undercolor",
            "#17191fee",
            *panels,
            "+append",
            str(d / "cycles_laugh_steps.png"),
        ],
        check=True,
        timeout=60,
    )


def compare(profile, d, label, poses, views, px):
    """Hold camera, lighting and reference steady across poses."""
    panels = []
    for view in views:
        x, y, w, h, *_ = profile.VIEWS[view]
        panels += [
            "(",
            str(
                d.parent
                / "targets"
                / getattr(profile, "TARGETS", {}).get(view, profile.TURNAROUND)
            ),
            "-crop",
            f"{w}x{h}+{x}+{y}",
            "+repage",
            "-resize",
            f"{px}x",
            "-annotate",
            "+4+5",
            "target",
            ")",
        ]
        for pose in poses:
            panels += [
                "(",
                str(d / f"cycles_{label}_{pose}_{view}.png"),
                "-annotate",
                "+4+5",
                f"cycles / {pose} / {view}",
                ")",
            ]
    subprocess.run(
        [
            "magick",
            "-font",
            "DejaVu-Sans",
            "-pointsize",
            "15",
            "-gravity",
            "NorthWest",
            "-fill",
            "white",
            "-undercolor",
            "#17191fee",
            *panels,
            "+append",
            str(d / f"cycles_{label}.png"),
        ],
        check=True,
        timeout=90,
    )
