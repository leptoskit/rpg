"""Render the neutral sculpt and measure the portrait through the same camera."""

import argparse
import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent / "people"))
sys.dont_write_bytecode = True


# 5th to 95th percentiles as scale checks, not individual likeness targets.
# Men, FAA HF-STD-001B, exhibit 5.12.3.2.1 (14), and ISO/TS 16976-2:2015,
# table 3. Surface landmarks on a mesh approximate caliper measurements.
def dimensions(p):
    import face

    x, y, z = p[:11248].T
    landmark = p[face.L]
    return {
        "Crown to chin": [float(y.max() - landmark[8, 1]), 218, 247],
        "Cranial breadth": [float(np.ptp(x[y > 25])), 144, 163],
        "Glabella to occiput": [float(p[1398, 2] - z[y > 0].min()), 185, 210],
        "Cheekbone width": [
            float(np.ptp(x[(y < 0) & (y > -28) & (z > -60)])),
            132,
            155,
        ],
        "Jaw angle width": [float(landmark[13, 0] - landmark[3, 0]), 105, 140],
        "Mouth width": [float(landmark[54, 0] - landmark[48, 0]), 44, 58],
    }


def measure(out, profile, mesh, centre, camera, basis):
    """Offsets in the picture plane at eye depth. Right and down are positive."""
    import bake
    import face

    ids = bake.source_indices(mesh)
    p = (np.array([v.co for v in mesh.vertices]) - centre) * 1000
    local = p @ basis
    uv = face.project(local, camera)
    lookup = {k: i for i, k in enumerate(ids)}
    spans = dimensions(local[[lookup[i] for i in range(11248)]])
    print("Spans in mm", spans, flush=True)
    rows = []

    def record(name, target, point):
        delta = (point - target) / camera[3]
        rows.append([name, *target, *point, *delta])
        print(name, delta.round(1), flush=True)

    # Trace the hairline itself, even though the groom is hidden.
    x, y, z = p.T
    edge = z - profile.scalp_boundary(x, y)[0]
    ij = np.asarray([e.vertices[:] for e in mesh.edges])
    a, b = ij[(edge[ij[:, 0]] * edge[ij[:, 1]] < 0) & (y[ij[:, 0]] < 38)].T
    w = edge[a] / (edge[a] - edge[b])
    hair = uv[a] + w[:, None] * (uv[b] - uv[a])
    record("Hairline", (1126, 91), hair[abs(hair[:, 0] - 1126).argmin()])
    for label, k in [
        ("Brow near", 19),
        ("Brow far", 24),
        ("Near outer", 36),
        ("Near inner", 39),
        ("Far inner", 42),
        ("Far outer", 45),
        ("Bridge", 27),
        ("Tip", 30),
        ("Wing near", 68),
        ("Wing far", 69),
        ("Mouth near", 48),
        ("Mouth far", 54),
        ("Jaw angle", 3),
        ("Ear top", 73),
        ("Lobe", 75),
    ]:
        record(label, profile.THREE[k], uv[lookup[(face.L + profile.EXTRA)[k]]])
    for label, k, target in [
        ("Chin (estimate)", face.L[8], (1150, 593)),
        ("Temple near", 1871, (945, 238)),
        ("Temple far", 4071, (1217, 244)),
        ("Cheek near", 1153, (1036, 377)),
        ("Cheek far", 3428, (1225, 376)),
    ]:
        record(label, target, uv[lookup[k]])
    # The cloth and beard obscure one edge. Report the actual frontal
    # section separately from the image-space offsets.
    dz = z + 126
    i, j = ij[(dz[ij[:, 0]] * dz[ij[:, 1]] < 0) & (abs(x[ij[:, 0]]) < 110)].T
    section = x[i] + dz[i] / (dz[i] - dz[j]) * (x[j] - x[i])
    width = float(np.ptp(section))
    projected = uv[i, 0] + dz[i] / (dz[i] - dz[j]) * (uv[j, 0] - uv[i, 0])
    span = float(np.ptp(projected) / camera[3])
    print("Neck width", width, "projected", span, flush=True)
    (out / "registration.json").write_text(
        json.dumps(
            {
                "camera": camera.tolist(),
                "points": rows,
                "spans_mm": spans,
                "neck_mm": width,
                "neck_projected_mm": span,
            },
            indent=2,
        )
    )


def main():
    import studio

    parser = argparse.ArgumentParser()
    parser.add_argument("art", type=Path)
    parser.add_argument("label")
    parser.add_argument("--samples", type=int, default=16)
    parser.add_argument("--views", nargs="+", default=["three", "front", "side"])
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    os.environ["PEOPLE_SOURCES"] = str(args.art.resolve() / "people-study/downloads")
    import age_lines
    import etebom as profile
    import face
    import game
    import model

    out = args.art.resolve() / (profile.NAME + "-real") / args.label
    out.mkdir(parents=True, exist_ok=True)
    sc = studio.new(args.samples)
    sc.cycles.device = "CPU"
    clay = studio.simple("Clay", (0.34,) * 3, 0.72)
    o, H, L, _, R, _, _, _, cameras, _ = model.build(profile, clay)
    for eye, _ in game.eyes(H, 0, profile):
        eye.data.materials[0] = clay
    centre = L[36:48].mean(0)
    measure(
        out,
        profile,
        o.data,
        centre,
        cameras[1],
        model.swap(R.T).T,
    )
    # Smooth first so small furrows have sufficient geometry. No image
    # texture, normal map or shader detail is attached to the clay.
    bpy.context.view_layer.objects.active = o
    o.modifiers[0].levels = 2
    bpy.ops.object.modifier_apply(modifier=o.modifiers[0].name)
    age_lines.carve(o.data, L)
    cam = bpy.data.cameras.new("Measured lens")
    co = bpy.data.objects.new("Measured lens", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    cam.sensor_fit = "HORIZONTAL"
    matched = dict(zip(("front", "three", "side"), cameras))
    low = {"low": (27, 10, 0), "boy": (0, 21, 0)}
    for view in args.views:
        if view in matched:
            camera = matched[view]
            left, top, width, height = profile.VIEWS[view][:4]
        else:
            left, top, width, height = 0, 0, 660, 760
            camera = np.array([*low[view], 2.49, 368 if view == "low" else 330, 326])
        sc.render.resolution_x, sc.render.resolution_y = width, height
        axes = model.swap(face.rotation(*camera[:3]) @ R.T).T
        co.rotation_euler = Matrix(axes).to_euler()
        co.location = centre + axes[:, 2] * face.DISTANCE / 1000
        cam.lens = face.DISTANCE * 36 * camera[3] / width
        cam.shift_x = (left + width / 2 - camera[4]) / width
        cam.shift_y = (camera[5] - top - height / 2) / width
        key = studio.area(
            sc,
            Vector(centre + axes @ [-0.47, 0.86, 1.08]),
            26,
            0.94,
            Vector(centre),
            (1, 1, 1),
        )
        sc.view_settings.exposure = 0.53
        sc.render.filepath = str(out / ("cycles_" + view + ".png"))
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(key, do_unlink=True)


if __name__ == "__main__":
    main()
