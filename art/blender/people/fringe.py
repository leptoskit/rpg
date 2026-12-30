"""Carry the loose warp into L1 as a cutout in the existing cotton draw."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import cloth_normals
import surface_map
from lap_shape import accessor
from sash_cover import primitive


def fringe(doc, data, actor):
    """Extend the fitted L1 hem, including all five animated cloth controls."""
    if actor.name != "dad_L1.glb":
        raise ValueError("Expected Dad at L1")
    src = bytes(data)
    part = primitive(doc, "Lap wrap")
    attrs = part["attributes"]
    uv = accessor(doc, src, attrs["TEXCOORD_1"])
    rim = np.flatnonzero(abs(uv[:, 1] - 0.35) < 1e-5)
    rim = rim[np.argsort(uv[rim, 0])]
    if len(rim) != 43 or "COLOR_0" in attrs:
        raise ValueError("Expected the original 42 spans of the L1 hem")
    # Nine intervals per span give 756 new triangles. Join both rows
    # continuously so the fringe follows the same bends as the cloth.
    n = 9 * (len(rim) - 1) + 1
    s = np.linspace(0, len(rim) - 1, n)
    i = np.minimum(s.astype(int), len(rim) - 2)
    a, b, t = rim[i], rim[i + 1], (s - i)[:, None]
    rng = np.random.default_rng(2016)
    lengths = rng.uniform(0.006, 0.018, n)
    changed = {}

    def extend(index, base, rows):
        acc = doc["accessors"][index]
        new = np.concatenate((base, rows.astype(base.dtype)))
        acc["count"] = len(new)
        if "min" in acc:
            acc.update(min=new.min(0).tolist(), max=new.max(0).tolist())
        if sparse := acc.get("sparse"):
            ids = np.flatnonzero(new.any(1))
            if sparse["indices"]["componentType"] != 5123 or "bufferView" in acc:
                raise ValueError("Expected the sparse Blender walk controls")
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
        rows = np.vstack((line, line))
        if name == "POSITION":
            rows[n:, 1] -= lengths
        extend(index, base, rows)
    for target in part["targets"]:
        for index in target.values():
            base = cloth_normals.field(doc, src, index)
            line = base[a] * (1 - t) + base[b] * t
            extend(index, base, np.vstack((line, line)))
    index = part["indices"]
    start = np.arange(n - 1) + len(uv)
    tri = np.stack(
        (start, start + n, start + 1, start + 1, start + n, start + n + 1), 1
    )
    extend(index, accessor(doc, src, index), tri.reshape(-1, 1))
    colour = np.full((len(uv) + 2 * n, 4), 255, dtype="u1")
    colour[-2 * n :, :3] = rng.integers(50, 219, size=(2 * n, 1))
    # A peak just above cutoff leaves about one millimetre of yarn in
    # each eight-millimetre interval. Break up the roots and tips separately.
    peak = np.arange(n) % 2
    colour[-2 * n : -n, 3] = rng.integers(0, 44, n) + 120 * peak
    colour[-n:, 3] = rng.integers(0, 24, n) + 111 * peak
    attrs["COLOR_0"] = len(doc["accessors"])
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
