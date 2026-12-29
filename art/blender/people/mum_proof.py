"""Review the serialized character. Re-use the fitted eyes and lenses, never the source meshes."""

import subprocess
import time

import bpy
import mum
import mum_body
import numpy as np
import studio
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def face_pose(weights):
    """Drive the same named channels on the face, lashes and mouth parts."""
    for key in bpy.data.shape_keys:
        if key.key_blocks.get("Bell"):
            continue
        key.animation_data_clear()
        for block in key.key_blocks[1:]:
            block.value = weights.get(block.name, 0)
    bpy.context.view_layer.update()


def portrait(sc, out, label, arm, *, clay=False):
    if clay:
        plaster = studio.simple("Unpainted cast", (0.12,) * 3, 0.65)
        for obj in sc.objects:
            if obj.type != "MESH":
                continue
            if obj.data.name in ("Face", "Body"):
                obj.data.materials[0] = plaster
            elif obj.data.name in ("Coils", "Brass stud"):
                obj.hide_render = True
    arm.data.pose_position = "REST"
    face_pose(mum.AT_EASE)
    with np.load(out / "views.npz") as data:
        studio.portrait_cameras(
            sc, data["cameras"], data["R"], getattr(mum, "CAMERAS", {})
        )
        for width in (301,) if clay else (49, 301):
            tag = f"{label}_{width}"
            panels = []
            for view in ("front", "three", "side"):
                frame = out / f"cycles_{tag}_{view}.png"
                side = view == "side"
                px = round(width * 1.78) if side else width
                studio.shoot(mum, sc, data["eye"], view, px, frame)
                ref = out.parent / "targets" / f"target_mum_face_{view}.png"
                if side:
                    ref = out / "target_fit.png"
                for path, kind in ((ref, "target"), (frame, "cycles")):
                    crop = []
                    if side and kind == "target":
                        crop = [
                            "-gravity",
                            "NorthWest",
                            "-crop",
                            "240x280+1024+0",
                            "+repage",
                        ]
                    if side:
                        crop += [
                            "-resize",
                            f"{px}x",
                            "-gravity",
                            "NorthWest",
                            "-crop",
                            f"{px}x{round(width * 1.5)}+0+{round(width * 0.14)}",
                            "+repage",
                        ]
                    else:
                        crop = ["-resize", f"{width}x"]
                    panels.extend(
                        [
                            "(",
                            str(path),
                            *crop,
                            *(["-colorspace", "Gray"] if clay else []),
                            "-gravity",
                            "North",
                            "-background",
                            "#17191f",
                            "-splice",
                            "0x19",
                            "-annotate",
                            "+0+2",
                            kind,
                            ")",
                        ]
                    )
            subprocess.run(
                [
                    "magick",
                    "-font",
                    "DejaVu-Sans",
                    "-pointsize",
                    "11",
                    "-fill",
                    "white",
                    *panels,
                    "+append",
                    str(out / f"cycles_{tag}.png"),
                ],
                check=True,
                timeout=30,
            )


def expressions(sc, out, label, arm):
    """Drive every imported mesh that carries the requested facial shapes."""
    import expression

    arm.data.pose_position = "REST"
    with np.load(out / "views.npz") as data:
        studio.portrait_cameras(sc, data["cameras"], data["R"])
        eye = data["eye"]
    poses = {
        **expression.POSES,
        "laugh": mum.LAUGH_WEIGHTS,
        "blink": expression.paired(eyeBlink=1.0),
    }
    views = ("front", "landing")
    for pose, weights in poses.items():
        face_pose(weights)
        for view in views:
            studio.shoot(
                mum, sc, eye, view, 206, out / f"cycles_{label}_{pose}_{view}.png"
            )
    studio.compare(mum, out, label, poses, views, 206)


def mouth(sc, out, label, arm):
    arm.data.pose_position = "REST"
    with np.load(out / "views.npz") as data:
        studio.portrait_cameras(sc, data["cameras"], data["R"])
        eye = data["eye"]
    panels = []
    for title, weights in [
        ("open", {"jawOpen": 0.55}),
        ("laugh", mum.LAUGH_WEIGHTS),
    ]:
        face_pose(weights)
        path = out / f"cycles_{label}_mouth_{title}.png"
        studio.shoot(mum, sc, eye, "mouth", 400, path)
        panels.extend(["(", str(path), "-annotate", "+6+4", "cycles / " + title, ")"])
    subprocess.run(
        [
            "magick",
            "-font",
            "DejaVu-Sans",
            "-pointsize",
            "12",
            "-fill",
            "white",
            "-undercolor",
            "#17191f",
            "-gravity",
            "NorthWest",
            *panels,
            "+append",
            str(out / f"cycles_{label}_mouth.png"),
        ],
        check=True,
        timeout=30,
    )


def stand(arm):
    """Use the serialized clip for the body, fingers and face together."""
    clip = bpy.data.actions["Stand"]
    parts = {
        o.name: o.data.shape_keys
        for o in bpy.context.scene.objects
        if o.type == "MESH" and o.data.shape_keys
    }
    parts[arm.name] = arm
    for obj in parts.values():
        obj.animation_data_clear()
        if obj != arm:
            for block in obj.key_blocks[1:]:
                block.value = 0
    for slot in clip.slots:
        anim = parts[slot.name_display].animation_data_create()
        anim.action = clip
        anim.action_slot = slot
    if not arm.animation_data:
        raise ValueError("No armature on Stand")
    bpy.context.view_layer.update()


def pads(body):
    """Sample the sole at the ball and heel, independently of the bone pivot."""
    p = np.array([v.co for v in body.data.vertices])
    for side in (-1, 1):
        for y in (0.071, -0.058):
            mask = (p[:, 0] * side > 0) & (abs(p[:, 1] - y) < 0.032) & (p[:, 2] < 0.026)
            ix = np.flatnonzero(mask)
            if not len(ix):
                raise ValueError("Missing contact patch in bind pose")
            yield ix[np.argsort(p[ix, 2])[:12]]


def contacts(track):
    """Measure flat contacts after removing the rolling samples on either end."""
    for side, start in (("right", 0), ("left", 2)):
        foot = np.array(track)[:, start : start + 2]
        flat = np.maximum(foot[:, 0, 2], foot[:, 1, 2]) < 0.013
        edges = np.diff(np.r_[False, flat, False].astype(int))
        peak = None
        for first, last in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
            if last - first < 6:
                continue
            xy = foot[first + 1 : last - 1, :, :2]
            drift = np.linalg.norm(xy - xy[0], axis=2).max(axis=0)
            peak = max(peak or 0.0, float(drift.max()))
            print(
                "Flat contact",
                side,
                first,
                last - 1,
                "heel and ball mm",
                (1000 * drift).round(2),
                flush=True,
            )
        if peak is None:
            raise ValueError(f"No flat contact for the {side} foot")
        if peak >= 0.005:
            raise ValueError(f"{side} foot slides {peak * 1000:.2f} mm")


def check(sc, frames):
    """Locate collisions on the rest mesh after testing the deformed triangle pairs."""
    meshes = {o.data.name: o for o in sc.objects if o.type == "MESH"}
    body, wrap = meshes["Body"], meshes["Lap wrap"]
    deps = bpy.context.evaluated_depsgraph_get()
    zones = set()
    counts = []
    soles = list(pads(body))
    track = []
    for frame in frames:
        sc.frame_set(int(frame), subframe=float(frame % 1))
        if not np.allclose(body.matrix_world, wrap.matrix_world):
            raise ValueError("Test the body and wrapper in the same space")
        hits = BVHTree.FromObject(body, deps).overlap(BVHTree.FromObject(wrap, deps))
        posed = body.evaluated_get(deps)
        pts = posed.data.vertices
        track.append(
            [
                np.mean([posed.matrix_world @ pts[i].co for i in ids], axis=0)
                for ids in soles
            ]
        )
        counts.append(len(hits))
        for skin_face, _ in hits:
            x, _, z = body.data.polygons[skin_face].center
            zones.add((round(x, 1), round(z, 1)))
    print(
        "Crossings",
        np.count_nonzero(counts),
        "of",
        len(counts),
        "samples, peak",
        max(counts),
        "regions (x,z)",
        sorted(zones),
        flush=True,
    )
    if len(frames) > 1:
        contacts(track)
        z = np.array(track)[:, :, 2]
        print(
            "Lowest heel and ball heights mm",
            np.round(1000 * z.min(axis=0), 2),
            flush=True,
        )
    return max(counts)


def cycle_frames(arm):
    action = arm.animation_data.action
    if action.name.split("_")[0] != "Walk":
        raise ValueError("Expected the travelling cycle, got " + action.name)
    return np.linspace(0, action.frame_range[1], 73)


def figures(sc, out, arm, args):
    walking = args.stage == "walk"
    if walking:
        frames = cycle_frames(arm)
        check(sc, frames)
        shots = [(f"phase{i}", -28, frames[i]) for i in (0, 18, 36, 54)]
    else:
        stand(arm)
        check(sc, [0])
        shots = [("front", 0, 0), ("back", 180, 0), ("side", -90, 0)]
    grey = args.stage == "grey"
    if grey:
        mat = studio.simple("Fitting clay", (0.20,) * 3, 0.77)
        for obj in sc.objects:
            if obj.type == "MESH":
                for slot in obj.material_slots:
                    slot.material = mat
    sc.view_settings.exposure = 1.05
    cam = bpy.data.cameras.new("Turnaround")
    cam.type = "ORTHO"
    cam.ortho_scale = mum_body.HEIGHT * 1254 / (1218 - 30)
    sc.camera = bpy.data.objects.new("Photograph", cam)
    sc.collection.objects.link(sc.camera)
    sc.render.resolution_percentage = 100
    sc.render.resolution_y = 650
    sc.render.resolution_x = 226 if not walking else 402
    paths = []
    for label, angle, frame in shots:
        if walking:
            sc.frame_set(int(frame), subframe=float(frame % 1))
        centre = arm.matrix_world @ arm.pose.bones["pelvis"].head
        centre.z = mum_body.HEIGHT / 2 - 0.004
        a = np.radians(angle)
        back = Vector((np.sin(a), -np.cos(a), 0))
        sc.camera.location = centre + back * 4
        studio.aim(sc.camera, centre)
        lamp = studio.area(
            sc, centre + back * 1.9 + Vector((-0.7, 0, 1.9)), 118, 2.9, centre
        )
        path = out / f"cycles_{args.label}_{args.stage}_{label}.png"
        sc.render.filepath = str(path)
        start = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(lamp, do_unlink=True)
        print("Cycles", label, round(time.perf_counter() - start, 2), "s", flush=True)
        if not walking:
            x = {"front": 40, "back": 430, "side": 845}[label]
            paths.extend(
                [
                    "(",
                    str(out.parent / "targets" / "target_05-mum-turnaround.png"),
                    "-gravity",
                    "NorthWest",
                    "-crop",
                    f"406x1254+{x}+0",
                    "+repage",
                    "-resize",
                    "x650",
                    *(["-colorspace", "Gray"] if grey else []),
                    "-annotate",
                    "+4+5",
                    "target / " + label,
                    ")",
                ]
            )
        paths.extend(
            [
                "(",
                str(path),
                "-gravity",
                "NorthWest",
                "-annotate",
                "+4+5",
                "cycles / " + label,
                ")",
            ]
        )
    subprocess.run(
        [
            "magick",
            "-font",
            "DejaVu-Sans",
            "-pointsize",
            "12",
            "-fill",
            "white",
            "-undercolor",
            "#181818",
            *paths,
            "+append",
            str(out / f"cycles_{args.label}_{args.stage}.png"),
        ],
        check=True,
        timeout=40,
    )


def render(args, out):
    sc = studio.new(args.samples)
    sc.cycles.device = "CPU"
    sc.cycles.transparent_max_bounces = 26
    sc.render.use_persistent_data = True
    sc["portrait_scale"] = mum.HEAD_SCALE
    sc.render.fps = 60
    path = (args.output or out) / f"mum_L{args.level}.glb"
    bpy.ops.import_scene.gltf(filepath=str(path))
    arm = next(o for o in sc.objects if o.type == "ARMATURE")
    print(
        "Imported",
        len(arm.data.bones),
        "bones",
        [(o.name, o.data.name) for o in sc.objects if o.type == "MESH"],
        flush=True,
    )
    if args.stage in ("portrait", "likeness"):
        portrait(sc, out, args.label, arm, clay=args.stage == "likeness")
    elif args.stage == "check":
        moving = check(sc, cycle_frames(arm))
        stand(arm)
        resting = check(sc, [0])
        if moving or resting:
            raise ValueError(f"Skin crosses the wrapper at level {args.level}")
    elif args.stage in ("expressions", "mouth"):
        if args.level >= 2 or (args.level and args.stage == "expressions"):
            raise ValueError("This level does not export the requested facial shapes")
        shoot = expressions if args.stage == "expressions" else mouth
        shoot(sc, out, args.label, arm)
    else:
        figures(sc, out, arm, args)


def overlay(path):
    """Compare the drawn trace with the silhouette in the actual rendered alpha."""
    import tomllib
    from pathlib import Path

    config = tomllib.loads(Path(mum.__file__).with_name(mum.PROFILE_FIT).read_text())
    spec = config["side"]
    im = bpy.data.images.load(str(path))
    w, h = im.size
    alpha = np.array(im.pixels).reshape(h, w, 4)[::-1, :, 3]
    lines = ["-fill", "none", "-strokewidth", "1.5"]
    for name, trace in spec["arcs"].items():
        goal = (np.array(trace)[:, ::-1] + 0.5) * [
            w / spec["size"][0],
            h / spec["size"][1],
        ] - 0.5
        rows = np.rint(goal[:, 1]).astype(int)
        cols = w - 1 - (alpha[rows, ::-1] > 0.5).argmax(1)
        if np.any(alpha[rows, cols] <= 0.5):
            raise ValueError(f"Missing profile at {name}")
        print(
            "Profile error in source px",
            name,
            round(float(np.mean(abs(cols - goal[:, 0])) * spec["size"][0] / w), 2),
        )
        for color, coords in (
            ("#ffb12a", goal),
            ("#00e1f2", np.column_stack([cols, rows])),
        ):
            lines.extend(
                [
                    "-stroke",
                    color,
                    "-draw",
                    "polyline " + " ".join(f"{x:.2f},{y:.2f}" for x, y in coords),
                ]
            )
    return [
        *lines,
        "-stroke",
        "none",
        "-fill",
        "#ffb12a",
        "-annotate",
        "+10+12",
        "target",
        "-fill",
        "#00e1f2",
        "-annotate",
        "+10+30",
        "cycles",
        "-fill",
        "white",
    ]


def clay(args, out):
    """Compare the unpainted forms. Retain the iris boundaries to judge the lids."""
    import bmesh
    import game
    import model
    import mum_face

    sc = studio.new(args.samples)
    sc.cycles.device = "CPU"
    sc.render.use_persistent_data = True
    plaster = studio.simple("Grey clay", (0.096,) * 3, 0.65)
    head, H, L, _, R, *_, cameras, _rest = model.build(mum, plaster)
    eye = L[36:48].mean(0)
    mum.neck(head.data, eye)
    mum_face.fit(head, H, L)
    bm = bmesh.new()
    bm.from_mesh(head.data)
    bmesh.ops.delete(
        bm, geom=[v for v in bm.verts if v.co.z < eye[2] - 0.237], context="VERTS"
    )
    bm.to_mesh(head.data)
    bm.free()
    head.modifiers[0].render_levels = 1
    studio.portrait_cameras(sc, cameras, R)
    for globe, side in game.eyes(H, 0, mum):
        me = globe.data
        me.materials.clear()
        for grey in (0.145, 0.018, 0.004):
            me.materials.append(studio.simple("Clay " + side, (grey,) * 3, 0.3))
        for poly in me.polygons:
            row = poly.index // 26
            poly.material_index = 2 if row < 2 else int(row < 5)
    panels = []
    for view in ("front", "three", "side"):
        path = out / f"cycles_{args.label}_{view}.png"
        width = 252 if view != "side" else 317
        sc.render.film_transparent = view == "side"
        sc.render.image_settings.color_mode = "RGBA"
        studio.shoot(mum, sc, eye, view, width, path)
        if view == "front":
            full = out / f"cycles_{args.label}_detail.png"
            studio.shoot(mum, sc, eye, view, 672, full)
            pair = []
            for kind, image in [
                ("target", out.parent / "targets" / "target_mum_face_front.png"),
                ("cycles", full),
            ]:
                pair.extend(
                    [
                        "(",
                        str(image),
                        "-resize",
                        "x1008",
                        "-colorspace",
                        "Gray",
                        "-gravity",
                        "NorthWest",
                        "-annotate",
                        "+8+6",
                        kind,
                        ")",
                    ]
                )
            subprocess.run(
                [
                    "magick",
                    "-font",
                    "DejaVu-Sans",
                    "-pointsize",
                    "16",
                    "-fill",
                    "white",
                    "-undercolor",
                    "#17191f",
                    *pair,
                    "+append",
                    str(out / f"cycles_{args.label}_pair.png"),
                ],
                check=True,
                timeout=30,
            )
        x, y, w, h, *_ = mum.VIEWS[view]
        frames = [(out / "target_fit.png", "target"), (path, "cycles")]
        if view == "side":
            frames.append((path, "overlay"))
        for image, kind in frames:
            panels += ["(", str(image), "-gravity", "NorthWest", "+repage"]
            if kind == "target":
                panels += [
                    "-crop",
                    f"{w}x{h}+{x}+{y}",
                    "+repage",
                    "-resize",
                    f"{width}x",
                ]
            panels += [
                "-colorspace",
                "Gray",
                "-background",
                "#aaaaaa",
                "-alpha",
                "remove",
                "-colorspace",
                "sRGB",
                *(overlay(path) if kind == "overlay" else []),
                "-gravity",
                "center",
                "-extent",
                f"{width}x378",
                "-gravity",
                "North",
                "-background",
                "#17191f",
                "-splice",
                "0x23",
                "-annotate",
                "+0+3",
                f"{kind} / {view}",
                ")",
            ]
    subprocess.run(
        [
            "magick",
            "-font",
            "DejaVu-Sans",
            "-pointsize",
            "13",
            "-fill",
            "white",
            *panels,
            "+append",
            str(out / f"cycles_{args.label}.png"),
        ],
        check=True,
        timeout=30,
    )
