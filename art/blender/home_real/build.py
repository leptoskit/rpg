"""Home at the end of the track. Run in Blender with -t 4."""

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1]), str(HERE.parent / "square_real")]
import scene
from belongings import stool
from hall import dais
from place.geometry import Batch
from survey import ORIGIN, RIDGE, WEST, join, placement


def floor(out, mat):
    seam, normals = join(out / "home_join.json")
    b = Batch()
    p = seam.copy()
    edge = p.copy()
    edge[:, 0], edge[:, 2] = 63.5, 0
    end = edge.copy()
    end[:, 0] = 89
    rows = np.stack([p, edge, end], axis=1)
    b.grid(rows, 1, rows[:, :, :2])
    obj = b.make("yard", mat)
    ns = np.array([v.normal[:] for v in obj.data.vertices])
    ns[::3] = normals
    obj.data.normals_split_custom_set_from_vertices(ns.tolist())
    # In the bench the Landing itself is absent.
    apron = Batch()
    x, y = np.meshgrid(np.linspace(49, 62, 38), p[:, 1])
    z = p[:, 2, None] + (x - 62) * 0.055
    apron.grid(np.stack([x, y, z], axis=-1), 1)
    apron.make("review_track", mat)


def face(b, a, c, h, base=0.15):
    coords = np.array([a, c])
    grid = np.array([np.column_stack((coords, [z, z])) for z in (base, h)])
    b.grid(grid, 1)


def house(level, clay, timber, straw):
    wall, frame, roof = Batch(), Batch(), Batch()
    for main in [True, False]:
        x0, x1, y0, y1 = (WEST, 74, 111.0, 123.0) if main else (63.6, 73, 104.1, 106.8)
        start = x0 - (1.05 if main else 0)
        centre = np.array([(start + x1) / 2, (y0 + y1) / 2])
        dais(wall, level, centre, [(x1 - start) / 2 + 0.24, (y1 - y0) / 2 + 0.22], 0.19, 0.15)
        h = 3.35 if main else 2.85
        for a, c in [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]:
            if main and a[0] == c[0] == WEST:
                face(wall, a, (WEST, 113), h)
                face(wall, (WEST, 111.75), c, h)
                face(wall, (WEST, 113), (WEST, 111.75), h, 2.18)
                for y in [111.75, 113]:
                    frame.tube([[WEST - 0.03, y, 0.15], [WEST - 0.03, y, 2.22]], 0.107, 1, 9)
                frame.tube([[WEST - 0.03, 111.58, 2.18], [WEST - 0.03, 113.17, 2.18]], 0.115, 1, 9)
                for y in [111.36, 122.64]:
                    frame.tube([[65.99, y, 0.15], [66.06, y, 2.79]], 0.084, 1, 10)
            elif not main and a[1] == c[1] == y1:
                face(wall, a, (67.8, y1), h)
                face(wall, (66.6, y1), c, h)
                face(wall, (67.8, y1), (66.6, y1), h, 2.1)
                for x in [64, 68, 72.6]:
                    frame.tube([[x, y1 + 0.9, 0], [x, y1 + 0.87, 2.39]], 0.078, 1, 9)
            else:
                face(wall, a, c, h)
        e = 2.52 if main else 2.21
        corners = [
            [x0 - 1.48, y0 - 1.07, e],
            [x1 + 1.1, y0 - 1.07, e],
            [x1 + 1.1, y1 + 1.31, e],
            [x0 - 1.48, y1 + 1.31, e],
        ]
        left, right = (
            [[RIDGE[0], 114, RIDGE[2]], [RIDGE[0], 120, RIDGE[2]]]
            if main
            else [[65.2, 105.4, 4.28], [71.6, 105.4, 4.28]]
        )
        ridge = [left, left, right, right] if main else [left, right, right, left]
        for i in range(4):
            roof.grid([[corners[i - 1], corners[i]], [ridge[i - 1], ridge[i]]], 1)
    wall.make("walls", clay)
    frame.make("posts", timber)
    roof.make("thatch", straw)
    stool(timber, "stool", (66.58, 118.52, 0.15), 0.38, level, 17)


def grey(out):
    floor(out, scene.flat("ground", (0.31,) * 3))
    house(2, *[scene.flat(name, (tone,) * 3) for name, tone in [("clay", 0.49), ("posts", 0.19), ("roof", 0.27)]])
    scene.figure(0, 0, 1.27)
    for o in bpy.context.scene.objects:
        if o.data.materials[0].name == "figure":
            x, y, z = o.location
            o.location = (66.16 - y, 116.9 + x, 0.15 + z)
            o.rotation_euler.z = 1.570796327


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("action", choices=["grey"])
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = args.out.resolve()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    grey(out)
    for o in bpy.context.scene.objects:
        o.location = np.array(o.location) - ORIGIN
    bpy.ops.export_scene.gltf(filepath=str(out / "home_grey.glb"), export_format="GLB", export_animations=False)
    (out / "placement.json").write_text(json.dumps(placement(), indent=2) + "\n")
    import dawn

    dawn.write(out, "home_grey.glb")


if __name__ == "__main__":
    main()
