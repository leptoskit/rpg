"""Check the neutral against the three reference views and a lower eyeline."""

import json
from pathlib import Path
from types import SimpleNamespace

import bpy
import efiong
import face
import game
import model
import numpy as np
import studio
from eyes import sphere
from mathutils import Matrix, Vector


def measurements(head):
    # Supplementary Table 2, males 16–24, mean and SD in mm.
    # https://pmc.ncbi.nlm.nih.gov/articles/PMC8783922/
    # These are comparison bands for the design. The measured cohort was
    # not restricted by stature. Endpoints on the template are proxies.
    p = head[face.L + efiong.EXTRA] * 1000
    pupils = [sphere(head[i : i + 770])[0] for i in (21451, 23021)]
    rows = []
    for title, value, mean, sd in [
        ("Midface height", abs(p[27, 2] - p[33, 2]), 50.43, 3.41),
        ("Lower face height", abs(p[33, 2] - p[8, 2]), 69.25, 6.20),
        ("Cheekbone span", p[86, 0] - p[85, 0], 139.50, 6.28),
        ("Jaw span", p[13, 0] - p[3, 0], 124.32, 7.68),
        ("Pupil spacing", abs(pupils[0][0] - pupils[1][0]) * 1000, 68.17, 3.63),
        ("Inner eye spacing", p[42, 0] - p[39, 0], 35.83, 3.02),
        ("Eye opening", np.linalg.norm(p[39] - p[36]), 28.56, 2.37),
        ("Nose width", p[69, 0] - p[68, 0], 42.23, 2.83),
        ("Mouth width", p[54, 0] - p[48, 0], 52.04, 4.12),
    ]:
        lo, hi = mean - 2 * sd, mean + 2 * sd
        rows.append([title, round(float(value), 1), round(lo, 1), round(hi, 1)])
        print(f"{title:20} {value:5.1f} mm    {lo:5.1f} – {hi:5.1f}", flush=True)
    return rows


def render(sc, out: Path, head, rotation, cameras):
    out.mkdir(exist_ok=True, parents=True)
    eye = head[face.L[36:48]].mean(0)
    # The iris and pupil identify the lid contact without a skin or iris map.
    eyes = SimpleNamespace(
        GAZE=(0, -5, 5 * rotation[1, 2]), SCLERA=1, IRIS_RADIUS=0.00615
    )
    for globe, _ in game.eyes(head, 0, eyes):
        globe.data.materials.clear()
        for name, gray in (("Eye", 0.39), ("Iris", 0.11), ("Pupil", 0.022)):
            globe.data.materials.append(studio.simple(name, (gray,) * 3, 0.61))
        for poly in globe.data.polygons:
            row = poly.index // 26
            poly.material_index = 2 if row < 2 else 1 if row < 5 else 0
    lens = bpy.data.cameras.new("Turnaround")
    lens.sensor_fit = "HORIZONTAL"
    camera = bpy.data.objects.new("Turnaround", lens)
    sc.collection.objects.link(camera)
    sc.camera = camera
    sc.view_settings.exposure = 0.54
    sc.render.resolution_x, sc.render.resolution_y = 480, 489
    # The first three use the fitted cameras exactly, so a pixel in the clay
    # and the same pixel in the drawing can be compared directly.
    report = {"dimensions": measurements(head), "cameras": cameras.tolist()}
    np.savez_compressed(
        out / "head.npz",
        # Back to the frame of the fit: Y up, Z forward, millimetres.
        head=(head - eye)[:, [0, 2, 1]] * [1, 1, -1] @ rotation * 1000,
        rotation=rotation,
        eye=eye,
        cameras=cameras,
    )
    for i, view in enumerate(("front", "three", "side", "boy")):
        x, y, w, h = efiong.VIEWS[view if i < 3 else "three"]
        cam = cameras[i if i < 3 else 1].copy()
        if i == 3:
            # Rest eye height in the boy's game rig. Use world up here,
            # independent of the head-to-body registration rotation.
            cam[:3] = [20, np.degrees(np.arcsin((eye[2] - 1.162) / 1.32)), 0]
            cam[4:] = [x + w * 0.59, y + 305]
        axes = face.rotation(*cam[:3])
        if i != 3:
            axes = axes @ rotation.T
        axes = model.swap(axes).T
        camera.rotation_euler = Matrix(axes).to_euler()
        camera.location = eye + axes[:, 2] * face.DISTANCE / 1000
        if i == 3:
            report["boy_eye_height_m"] = camera.location.z
        lens.lens = face.DISTANCE * 36 * cam[3] / w
        lens.shift_x = (x + w / 2 - cam[4]) / w
        lens.shift_y = (cam[5] - y - h / 2) / w
        report[view] = cam.tolist()
        key = studio.area(
            sc, Vector(eye + axes @ [-0.79, 0.87, 0.72]), 29, 0.90, Vector(eye)
        )
        fill = studio.area(
            sc, Vector(eye + axes @ [0.96, 0.42, 0.68]), 6.8, 1.15, Vector(eye)
        )
        sc.render.filepath = str(out / f"cycles_{view}.png")
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(key, do_unlink=True)
        bpy.data.objects.remove(fill, do_unlink=True)
        if i == 3:
            continue
        # One hard light from the side shows a dent that soft light hides.
        rake = studio.area(
            sc, Vector(eye + axes @ [-1.3, 0.5, 0.45]), 32, 0.35, Vector(eye)
        )
        sc.render.filepath = str(out / f"cycles_{view}_rake.png")
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(rake, do_unlink=True)
    (out / "proportions.json").write_text(json.dumps(report, indent=2))
