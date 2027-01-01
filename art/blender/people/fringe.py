"""Carry the loose warp of the hem into levels 1, 2 and 3, in the cotton's own draw.

Level 0 hangs 488 bundles of undyed yarn from the hem. Together they read as a
bright frayed line. Level 1 cuts the same share of bundles out of a strip,
level 2 hangs plain teeth and level 3, where a bundle is a fraction of a pixel,
a narrow band that covers as much as they do.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import cloth_normals
import surface_map
from lap_shape import accessor
from sash_cover import primitive

# Spans of the hem at each level, and the pieces of fringe on each span.
SPANS = {1: (42, 9), 2: (26, 8), 3: (16, 1)}


def pattern(level, rng):
    """Places along the hem in spans, how far each hangs in metres, and the faces."""
    spans, pieces = SPANS[level]
    count = spans * pieces
    line = np.linspace(0, spans, count + 1)
    i = np.arange(count)
    if level == 2:
        # One tooth to a piece, its root as wide as the piece.
        tip = line[:-1] + (0.5 + rng.uniform(-0.3, 0.3, count)) / pieces
        along = np.r_[line, tip]
        drop = np.r_[np.zeros(count + 1), rng.uniform(0.012, 0.021, count)]
        return along, drop, np.stack((i, i + count + 1, i + 1), 1)
    # A whole bundle is 10 to 19 mm long and the far band half as much,
    # because half of what hangs there is the gaps between them.
    reach = (0.011, 0.020) if level == 1 else (0.0075, 0.0085)
    along = np.r_[line, line]
    drop = np.r_[np.zeros(count + 1), rng.uniform(*reach, count + 1)]
    low = i + count + 1
    quads = np.stack((i, low, i + 1, i + 1, low, low + 1), 1)
    return along, drop, quads.reshape(-1, 3)


def cut_out(doc, part, cloth, n, rng, changed):
    """Leave bundles of yarn between gaps, all of it cream and the cloth as it was."""
    half = n // 2
    colour = np.full((cloth + n, 4), 255, dtype="u1")
    colour[cloth:, :3] = rng.integers(205, 256, size=(n, 1))
    # A bundle is two thirds of its eight millimetres at the root and a third
    # at the tip. Break up the two rows separately.
    peak = np.arange(half) % 2
    colour[cloth:-half, 3] = rng.integers(0, 60, half) + 195 * peak
    colour[-half:, 3] = rng.integers(0, 24, half) + 140 * peak
    part["attributes"]["COLOR_0"] = len(doc["accessors"])
    doc["accessors"].append(
        {
            "bufferView": len(doc["bufferViews"]),
            "componentType": 5121,
            "normalized": True,
            "count": len(colour),
            "type": "VEC4",
        }
    )
    changed[len(doc["bufferViews"])] = colour.tobytes()
    doc["bufferViews"].append({"buffer": 0, "target": 34962})
    doc["materials"][part["material"]].update(alphaMode="MASK", alphaCutoff=0.44)


def fringe(doc, data, actor):
    """Extend the fitted hem, including all five animated cloth controls."""
    level = {f"dad_L{n}.glb": n for n in SPANS}[actor.name]
    src = bytes(data)
    part = primitive(doc, "Lap wrap")
    attrs = part["attributes"]
    uv = accessor(doc, src, attrs["TEXCOORD_1"])
    rim = np.flatnonzero(abs(uv[:, 1] - 0.35) < 1e-5)
    rim = rim[np.argsort(uv[rim, 0])]
    if len(rim) != SPANS[level][0] + 1 or "COLOR_0" in attrs:
        raise ValueError(f"Expected the original {SPANS[level][0]} spans of the hem")
    # Join both rows continuously so the fringe follows the same bends as
    # the cloth.
    rng = np.random.default_rng(2016)
    s, drop, tri = pattern(level, rng)
    n = len(s)
    i = np.minimum(s.astype(int), len(rim) - 2)
    a, b, t = rim[i], rim[i + 1], (s - i)[:, None]
    changed = {}

    def extend(index, base, rows):
        acc = doc["accessors"][index]
        new = np.concatenate((base, rows.astype(base.dtype)))
        acc["count"] = len(new)
        if "min" in acc:
            acc.update(min=new.min(0).tolist(), max=new.max(0).tolist())
        if sparse := acc.get("sparse"):
            ids = np.flatnonzero(new.any(1))
            if "bufferView" in acc:
                raise ValueError("Expected the sparse Blender walk controls")
            # The smallest level counts its points in bytes until this adds some.
            sparse["indices"]["componentType"] = 5123
            sparse["count"] = len(ids)
            changed[sparse["indices"]["bufferView"]] = ids.astype("<u2").tobytes()
            changed[sparse["values"]["bufferView"]] = new[ids].tobytes()
        else:
            changed[acc["bufferView"]] = new.tobytes()

    # Combine weights by joint before interpolating across a span. Adjacent
    # skin vertices need not store the same four bones in the same order.
    joints = accessor(doc, src, attrs["JOINTS_0"])
    weights = accessor(doc, src, attrs["WEIGHTS_0"])
    blend = np.zeros((n, len(doc["skins"][0]["joints"])))
    for ix, fraction in ((a, 1 - t), (b, t)):
        np.add.at(blend, (np.arange(n)[:, None], joints[ix]), weights[ix] * fraction)
    bones = np.argsort(-blend)[:, :4]
    mix = np.take_along_axis(blend, bones, 1)
    mix /= mix.sum(1, keepdims=True)
    for name, index in attrs.items():
        base = accessor(doc, src, index)
        line = base[a] * (1 - t) + base[b] * t
        if name == "JOINTS_0":
            line = bones
        elif name == "WEIGHTS_0":
            line = mix
        elif name == "TEXCOORD_0":
            # The undyed yarn in wrap.cotton. Keep zero UV area on
            # the fringe so it never joins the measured warp grid.
            line[:] = (31 / 512, 1 - 29 / 512)
        elif name == "NORMAL":
            line /= np.linalg.norm(line, axis=1, keepdims=True)
        if name == "POSITION":
            line[:, 1] -= drop
        extend(index, base, line)
    for target in part["targets"]:
        for index in target.values():
            base = cloth_normals.field(doc, src, index)
            line = base[a] * (1 - t) + base[b] * t
            extend(index, base, line)
    index = part["indices"]
    extend(index, accessor(doc, src, index), (tri + len(uv)).reshape(-1, 1))
    if level == 1:
        cut_out(doc, part, len(uv), n, rng, changed)
    data.clear()
    for j, view in enumerate(doc["bufferViews"]):
        payload = changed.get(j)
        if payload is None:
            offset = view.get("byteOffset", 0)
            payload = src[offset : offset + view["byteLength"]]
        view.update(byteOffset=len(data), byteLength=len(payload))
        data.extend(payload)
        data.extend(bytes(-len(data) % 4))


if __name__ == "__main__":
    surface_map.finish(fringe)
