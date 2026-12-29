"""A hand-coiled clay pot with a painted band.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/pot.py -- OUT_DIR [--size 1024] [--samples 64] [--reuse]
"""

import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import kit
from kit import Patch, fbm, mix, noise, smoothstep, srgb
from shapes import curve, stack

CLAY = srgb("a5633f")
CLAY_LIGHT = srgb("c48a62")
RED = srgb("7d2f1e")
KAOLIN = srgb("eee0c4")
SOOT = srgb("2b201c")

# Outside from the foot to the lip, then down inside the neck.
PROFILE = [
    (0.0, 0.004),
    (0.10, 0.0),
    (0.175, 0.045),
    (0.232, 0.13),
    (0.246, 0.215),
    (0.216, 0.30),
    (0.155, 0.365),
    (0.122, 0.40),
    (0.123, 0.425),
    (0.158, 0.455),
    (0.166, 0.468),
    (0.155, 0.477),
    (0.132, 0.465),
    (0.105, 0.42),
    (0.112, 0.38),
    (0.150, 0.34),
    (0.06, 0.24),
    (0.0, 0.235),
]
LIP = 10.5 / 17  # where the profile turns inwards
SPLIT = 0.80  # the outside gets this much of the texture's height


def place(p):
    """Leans and dents the pot, as hands do."""
    q = np.array(p, dtype=float)
    rise = p[:, 2] / 0.47
    q[:, 0] += 0.010 * rise**2 + 0.010 * noise(p, 4.5, 1)
    q[:, 1] += 0.010 * noise(p, 4.5, 2)
    q[:, 2] += 0.004 * p[:, 0] / 0.2 * smoothstep(0.5, 1.0, rise)
    return q


def lathe(start, end):
    def shape(u, v):
        ring = curve(PROFILE, start + (end - start) * v)
        a = u * 2 * np.pi + np.pi / 2  # the seam goes at the back
        r = np.maximum(ring[:, 0], 0)
        return stack(r * np.cos(a), r * np.sin(a), ring[:, 1])

    return shape


def clay(p):
    broad, fine = fbm(p, 7, 3, 11), fbm(p, 55, 4, 12)
    coil = np.sin(p[:, 2] * 2 * np.pi / 0.032 + 2.5 * broad)
    color = mix(CLAY, CLAY_LIGHT, np.clip(0.45 + 0.7 * broad + 0.15 * fine, 0, 1))
    grit = smoothstep(0.55, 0.75, noise(p, 210, 13))
    color = mix(color, KAOLIN * 0.8, grit * 0.35)
    return 0.0011 * coil + 0.0009 * fine + 0.003 * broad, color, 0.82 + 0.08 * fine


def coat(color, height, rough, paint, mask, p, seed, shine=0.55):
    wear = smoothstep(-0.60, -0.25, fbm(p, 32, 4, seed))
    mask = mask * wear
    return mix(color, paint, mask), height + 0.0007 * mask, rough * (1 - mask) + shine * mask


def paint_outside(u, _v, p):
    height, color, rough = clay(p)
    z = p[:, 2] + 0.0035 * fbm(p, 14, 2, 21)
    turn = u + 0.002 * noise(p, 30, 22)

    def between(low, high):
        return smoothstep(low - 0.0015, low + 0.0015, z) * (1 - smoothstep(high - 0.0015, high + 0.0015, z))

    # Burnished red slip over the belly, then a white band with a black wave.
    color, height, rough = coat(color, height, rough, RED, between(0.130, 0.318), p, 23, 0.42)
    band = between(0.196, 0.268)
    color, height, rough = coat(color, height, rough, KAOLIN, band, p, 24, 0.6)
    t = (z - 0.196) / 0.072
    tri = np.abs(np.mod(turn * 12, 1) - 0.5) * 2
    diamond = smoothstep(-0.06, 0.06, 0.84 - np.abs(t - 0.5) * 2 - tri)
    color, height, rough = coat(color, height, rough, RED, diamond * band, p, 25)
    eye = smoothstep(-0.06, 0.06, 0.34 - np.abs(t - 0.5) * 2 - tri)
    color, height, rough = coat(color, height, rough, KAOLIN, eye * band, p, 26)
    corner = smoothstep(-0.06, 0.06, np.abs(t - 0.5) * 2 + tri - 1.36)
    color, height, rough = coat(color, height, rough, SOOT, corner * band, p, 27)
    for low, high in ((0.186, 0.193), (0.271, 0.278)):
        color, height, rough = coat(color, height, rough, SOOT, between(low, high), p, 28)
    wave = np.abs(z - 0.158 - 0.008 * np.sin(turn * 2 * np.pi * 18))
    color, height, rough = coat(color, height, rough, KAOLIN, 1 - smoothstep(0.0022, 0.0042, wave), p, 29)
    across = (np.mod(turn * 36, 1) - 0.5) * 2 * np.pi * 0.20 / 36
    dots = 1 - smoothstep(0.0045, 0.0065, np.hypot(across, z - 0.298))
    color, height, rough = coat(color, height, rough, KAOLIN, dots, p, 30)
    lip = smoothstep(0.446, 0.450, p[:, 2])
    color, height, rough = coat(color, height, rough, RED, lip, p, 31, 0.45)
    # A row of finger dents under the lip.
    dent = np.exp(-(((np.mod(turn * 30, 1) - 0.5) * 3.4) ** 2) - ((p[:, 2] - 0.412) / 0.007) ** 2)
    height = height - 0.0045 * dent
    # Smoke from the cooking fire.
    smoke = (1 - smoothstep(0.02, 0.17, p[:, 2] + 0.10 * fbm(p, 6, 3, 32))) * 0.85
    return height, mix(color, SOOT, smoke), rough


def paint_inside(_u, _v, p):
    height, color, rough = clay(p)
    return height, mix(color, SOOT, 0.75 * (1 - smoothstep(0.36, 0.47, p[:, 2]))), rough


def lug(side):
    """A small handle pressed on to the shoulder."""
    points = [(0.180, 0.300), (0.238, 0.316), (0.258, 0.346), (0.230, 0.374), (0.115, 0.378)]

    def shape(u, v):
        ring, ahead, behind = (curve(points, v + d) for d in (0, 0.01, -0.01))
        tangent = ahead - behind
        tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
        a = u * 2 * np.pi
        thick = 0.014 + 0.006 * np.abs(v * 2 - 1) ** 3
        out = np.cos(a) * thick
        return stack(
            side * (ring[:, 0] - tangent[:, 1] * out), side * np.sin(a) * thick * 1.35, ring[:, 1] + tangent[:, 0] * out
        )

    def paint(_u, _v, p):
        height, color, rough = clay(p)
        return height, mix(color, RED, np.full(len(p), 0.35)), rough

    return Patch(shape, paint, (0.004, 0.004, 0.40, 0.076), closed=True, flip=side > 0)


def parts():
    outside = Patch(lathe(0, LIP), paint_outside, (0.0, 1 - SPLIT, 1.0, 1.0), closed=True, pole0=True)
    inside = Patch(lathe(LIP, 1), paint_inside, (0.0, 0.084, 1.0, 1 - SPLIT - 0.004), closed=True, pole1=True)
    rows = np.array([0, 1.2, 2, 2.6, 3.2, 3.8, 4.4, 5, 5.7, 6.5, 7.3, 8.2, 9, 9.8, 10.5]) / 10.5
    return [
        (outside, (30, rows), (2048, 900), False),
        (inside, (30, [0, 0.12, 0.3, 0.5, 0.72, 1]), (1024, 260), False),
        (lug(1), (7, 7), (300, 200), False),
        (lug(-1), (7, 7), None, True),
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--reuse", action="store_true", help="keep the textures already in OUT_DIR")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = os.path.abspath(options.out)
    os.makedirs(out, exist_ok=True)
    start = time.perf_counter()
    kit.reset()
    if options.reuse:
        images = kit.load_maps("pot", out)
    else:
        low, high = kit.MeshData(), kit.MeshData()
        for patch, coarse, dense, shared in parts():
            if not shared:
                kit.add_low(low, patch, *coarse, place=place)
                kit.add_high(high, patch, *(max(8, n * options.size // 1024) for n in dense), place=place)
        low, high = low.build("bake_low"), high.build("bake_high")
        maps = kit.bake(low, high, options.size, cage=0.008, ao_samples=options.samples, ao_distance=0.2)
        for obj in (low, high):
            bpy.data.objects.remove(obj)
        images = kit.save_maps("pot", maps, out, ao_in_color=0.3)
    mesh = kit.MeshData()
    for patch, coarse, _, _ in parts():
        kit.add_low(mesh, patch, *coarse, place=place)
    pot = mesh.build("pot")
    pot.data.materials.append(kit.pbr_material("pot", images))
    report = {
        "pot": {"triangles": kit.triangles(pot), "bytes": kit.export(pot, os.path.join(out, "pot.glb"))},
        "seconds": round(time.perf_counter() - start, 2),
    }
    with open(os.path.join(out, "pot.json"), "w") as file:
        json.dump(report, file, indent=2)
    print(json.dumps(report))


main()
