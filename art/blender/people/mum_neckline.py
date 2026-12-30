"""Turn Mum's upper selvedge back to a continuous ring on the rib cage."""

import numpy as np
from lap_shape import accessor


def height(points):
    """Standing upper edge in glTF metres, measured around the rib cage."""
    x, _, z = points.T
    return np.interp(
        np.abs(np.arctan2(x, z - 0.020)),
        [0, 0.58, 0.92, 1.26, 1.53, 1.8, 2.34, np.pi],
        [1.192, 1.192, 1.183, 1.15, 1.133, 1.133, 1.152, 1.155],
    )


def seam(p, faces):
    """Follow the skin edges at the turn, welding the atlas seams first."""
    _, reps, weld = np.unique(
        p.round(6), axis=0, return_index=True, return_inverse=True
    )
    tri = p[faces]
    c = tri.mean(1)
    chest = (np.abs(c[:, 0]) < 0.149) & (c[:, 1] > 1.05) & (c[:, 1] < height(c))
    chest |= (np.linalg.norm(tri - [0, 1.124, 0.020], axis=2) < 1e-5).any(1)
    edges = weld.ravel()[faces[chest][:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)]
    uniq, cnt = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    adj = {}
    for a, b in reps[uniq[cnt == 1]]:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    if not adj or any(len(v) != 2 for v in adj.values()):
        raise ValueError("The neckline must be one closed loop")
    ring = [next(iter(adj))]
    while True:
        u, v = adj[ring[-1]]
        n = v if len(ring) > 1 and u == ring[-2] else u
        if n == ring[0]:
            break
        ring.append(n)
    if len(ring) != len(adj):
        raise ValueError("Open neckline")
    return np.array(ring), weld.ravel()


def replace(doc, data, index, values):
    """Grow one dense, unshared Blender field to include the return."""
    field = doc["accessors"][index]
    values = np.ascontiguousarray(values)
    view = doc["bufferViews"][field["bufferView"]]
    view["byteOffset"] = len(data)
    view["byteLength"] = values.nbytes
    field["count"] = len(values)
    if "min" in field:
        field["min"] = values.min(0).tolist()
        field["max"] = values.max(0).tolist()
    data.extend(values.tobytes())
    data.extend(bytes(-len(data) % 4))


def turn(doc, data, meshes, level):
    """Fold the top back onto the skin and copy its exact joint binding."""
    body = meshes["Body"]["primitives"][0]
    panel = meshes["Lap wrap"]["primitives"][0]
    skin = body["attributes"]
    pos = accessor(doc, data, skin["POSITION"])
    face = accessor(doc, data, body["indices"]).reshape(-1, 3)
    ring, weld = seam(pos, face)
    # Keep the join just inside the outer roll, including at the underarms.
    for i in ring:
        pos[weld == weld[i], 1] = max(pos[i, 1], height(pos[[i]])[0] + 0.002)
    attrs = panel["attributes"]
    uv = accessor(doc, data, attrs["TEXCOORD_0"])
    top = np.flatnonzero((uv[:, 1] > uv[:, 1].max() - 0.0001) & (uv[:, 0] <= 0.716))
    top = top[np.argsort(uv[top, 0])]
    # Stop before the next pass over the same back corner at L3.
    if level == 3:
        top = top[:-1]
    outer = accessor(doc, data, attrs["POSITION"])[top]

    def angle(points):
        return np.unwrap(np.arctan2(points[:, 0], points[:, 2] - 0.02))

    if np.diff(angle(pos[ring])).mean() > 0:
        ring = ring[::-1]
    start = np.argmin(np.linalg.norm(pos[ring] - outer[0], axis=1))
    ring = np.roll(ring, -start)
    # Find the shortest set of stitches around both loops. Straight angle
    # order crosses the underarm of the coarse cage where it doubles back.
    inner = pos[ring]
    ends = np.vstack((inner, inner[0]))
    starts = np.vstack((outer, outer[0]))
    cost = np.linalg.norm(ends[:, None] - starts[None, :], axis=2) ** 2
    cost[0] = np.cumsum(cost[0])
    cost[1:, 0] = np.cumsum(cost[:, 0])[1:]
    for i in range(1, len(ends)):
        for j in range(1, len(starts)):
            cost[i, j] += min(cost[i - 1, j], cost[i, j - 1])
    triangles = []
    i, j = len(inner), len(outer)
    while i or j:
        r = len(uv) + i % len(inner)
        t = top[j % len(outer)]
        if not j or (i and cost[i - 1, j] < cost[i, j - 1]):
            i -= 1
            triangles.append((r, t, len(uv) + i))
        else:
            j -= 1
            triangles.append((r, t, top[j]))
    azimuth = angle(inner)
    inner_phase = (azimuth[0] - azimuth) / (2 * np.pi)
    # Material coordinates continue the turn into the darker reverse face.
    out = bytearray(data)
    for key, idx in attrs.items():
        if key == "TEXCOORD_0":
            extra = np.column_stack((0.70 * inner_phase, np.full(len(ring), 0.94)))
        elif key == "NORMAL":
            extra = np.tile([0, 1, 0], (len(ring), 1))
        else:
            extra = accessor(doc, data, skin[key])[ring]
        source = accessor(doc, data, idx)
        replace(doc, out, idx, np.vstack((source, extra)).astype(source.dtype))
    index = panel["indices"]
    tris = accessor(doc, data, index)
    replace(
        doc,
        out,
        index,
        np.vstack((tris, np.asarray(triangles, dtype=tris.dtype).reshape(-1, 1))),
    )
    return out, len(ring)
