"""Hold a smile to the outlines of a drawn portrait.

The scanned shapes give the muscles of a smile, not the smile of one person.
This finds the camera of the portrait from the parts of the face that a smile
hardly moves. Then one smooth field takes the lips the rest of the way.

Closed lips touch, so a smooth field on the resting face would drag one along
with the other. The field therefore lives on the same face with its jaw dropped,
where the lips lie far apart and only meet at the corners.

One picture says nothing about depth. Stretched lips lie back against the teeth,
so the fit takes their depth from the resting face, less a stated retreat.
"""

import numpy as np
import outline
import refine
import skin
from sculpt import smooth

SKIN = 11248
# The bag behind the lips moves with them.
LINING = 14062


def border(points, ring):
    """Where the painted edge of the lips crosses the edges of the mesh.

    The colour uses the same polygon, seen from the front. Returns two vertices
    and the mix between them, and True where the point is on the upper lip.
    """

    def edges(faces):
        rows = np.vstack([faces[:, [i, (i + 1) % 4]] for i in range(4)])
        return np.unique(np.sort(rows, axis=1), axis=0)

    import bases

    closed = np.vstack((ring, ring[:1]))
    flat = points[:, :2]
    distance = skin.seg(flat, closed[:, :2])
    signed = np.where(skin.inside(flat, ring[:, :2]), distance, -distance)
    near = skin.seg(points, closed) < 4
    a, b = edges(np.array(bases.topology()[:11144])).T
    keep = near[a] & near[b] & (signed[a] * signed[b] < 0)
    a, b = a[keep], b[keep]
    mix = signed[a] / (signed[a] - signed[b])
    where = points[a] + mix[:, None] * (points[b] - points[a])
    # Landmarks 48 to 54 run over the top, 54 back to 48 under the bottom.
    upper = skin.seg(where, ring[:7]) < skin.seg(where, closed[6:])
    return a, b, mix, upper


def lips(points, faces, marks, sign):
    """The skin of one lip, so its rolled edge can be found on its own."""
    x, y, z = points[:SKIN].T
    seam = points[marks[60:65]]
    side = (y - np.interp(x, seam[:, 0], seam[:, 1])) * sign
    corner = points[marks[54]]
    mask = (side > -0.6) & (side < 16) & (abs(x) < corner[0] + 5)
    return outline.Surface(faces[:11144], mask & (z > corner[2] - 22))


def columns(rest, marks):
    """Three rows down the middle of each lip: painted border, belly and edge.

    The belly is the front of the lip between the other two.
    """
    x, y, z = rest[:SKIN].T
    out = {}
    for name, borders, edges in (
        ("upper", (50, 51, 52), (61, 62, 63)),
        ("lower", (58, 57, 56), (67, 66, 65)),
    ):
        out[name] = rows = []
        for a, c in zip(marks[list(borders)], marks[list(edges)]):
            low, high = sorted((y[a], y[c]))
            near = (abs(x - x[a]) < 1.4) & (y > low + 1) & (y < high - 1)
            rows.append([int(a), int(np.where(near, z, -np.inf).argmax()), int(c)])
    return out


def register(points, config, faces, face):
    """The camera of the portrait. The mouth has no say in it."""
    marks = np.array(face.L)
    rows = [(marks[int(k)], *xy, 0.8) for k, xy in config["marks"].items()]
    view = {
        "inside": config["inside"],
        "arcs": [(np.array(a, float), 0.8) for a in config["face"].values()],
        "marks": rows,
        "loops": [
            (refine.loop(faces[:11144], *start), np.array([*t, t[0]], float), 0.8)
            for start, t in config["lids"].values()
        ],
    }
    options = {"steps": 14, "camera": [0.02] * 3 + [0.2, 0.01, 0.01], "tolerance": 2.0}
    still = np.zeros((SKIN, 3, 1))
    return refine.solve(
        points[:SKIN],
        still,
        (np.eye(1), np.zeros(1)),
        refine.skin_surface(faces),
        [view],
        [config["camera"]],
        face,
        options,
    )[2][0]


def follow(rest, posed, dropped, config, faces, face):
    """Displacements for the skin and the lining that finish the drawn smile.

    All three heads are in millimetres about the middle of the eyes: at rest,
    with the expression's own shapes applied, and with the jaw dropped.
    """
    marks = np.array(face.L)
    camera = register(posed, config, faces, face)
    a, b, mix, upper = border(rest[:SKIN], rest[marks[48:60]])

    def join(p):
        return p[a] + (p[b] - p[a]) * mix.reshape(-1, *[1] * (p.ndim - 1))

    middle = dropped[marks[[48, 54]]].mean(0)
    reach = np.linalg.norm((dropped - middle)[:SKIN] * [0.8, 0.8, 0.5], axis=1)
    pool = np.flatnonzero((reach < 62) & (dropped[:SKIN, 2] > middle[2] - 30))
    lip = columns(rest, marks)
    fixed = marks[48:68].tolist() + [t[1] for rows in lip.values() for t in rows]
    seeds = [int(np.flatnonzero(pool == v)[0]) for v in dict.fromkeys(fixed)]
    controls = dropped[pool[refine.spread(dropped[pool], config["controls"], seeds)]]
    inverse = refine.plate(controls)
    weights = refine.spline(controls, inverse, dropped[:LINING])
    gate = smooth(60, 34, np.linalg.norm((dropped - middle)[:LINING], axis=1))
    weights *= gate[:, None]
    n = len(controls)
    basis = np.zeros((LINING + len(a), 3, 3 * n))
    for k in range(3):
        basis[:LINING, k, k * n : (k + 1) * n] = weights
    basis[LINING:] = join(basis)
    value, vector = np.linalg.eigh((inverse[:n] + inverse[:n].T) / 2)
    energy = (vector * np.sqrt(np.maximum(value, 0))).T * config["bend"]
    rows = np.zeros((6 * n, 3 * n))
    for k in range(3):
        at = slice(k * n, (k + 1) * n)
        rows[at, at] = energy
        # One picture says nothing about depth.
        rows[(3 + k) * n : (4 + k) * n, at] = np.eye(n) * (0.25 if k == 2 else 0.05)
    extra, goals = [], []

    def ask(axis, terms, value, weight):
        row = np.zeros(3 * n)
        for v, amount in terms:
            row[axis * n : (axis + 1) * n] += amount * weights[v]
        extra.append(weight * row)
        goals.append(weight * value)

    for name, triples in lip.items():
        for triple in triples:
            for v, back in zip(triple, config["retreat"][name]):
                ask(2, [(v, 1)], rest[v, 2] - back - posed[v, 2], 1.5)
            # The belly keeps its share of the height. Otherwise the border
            # folds over it and the lip turns into a shelf.
            top, belly, edge = rest[triple, 1]
            share = (belly - top) / (edge - top)
            terms = list(zip(triple, (share - 1, 1, -share)))
            ask(1, terms, -sum(w * posed[v, 1] for v, w in terms), 1.5)
    traces = {k: np.array(t, float) for k, t in config["lips"].items()}
    at = LINING + np.arange(len(a))
    view = {
        "inside": config["inside"],
        "arcs": [
            (
                traces[f"{name}_in"][1:-1],
                1.4,
                lips(rest, faces, marks, sign),
                (config["inside"][0], config["inside"][1] - sign * 400),
            )
            for name, sign in (("upper", 1), ("lower", -1))
        ],
        "marks": [
            (marks[48], *traces["upper_out"][0], 2.0),
            (marks[54], *traces["upper_out"][-1], 2.0),
            # The lips stay together for a few millimetres at each end.
            *((marks[k], *xy, 1.5) for k, xy in config["ends"]),
        ],
        "loops": [
            (at[upper], traces["upper_out"], 1.2),
            (at[~upper], traces["lower_out"], 1.2),
        ],
    }
    options = {"steps": 16, "camera": [1e3] * 6, "tolerance": 4.0}
    base = np.vstack((posed[:LINING], join(posed)))
    prior = np.vstack((rows, extra)), np.r_[np.zeros(len(rows)), goals]
    _, moved, _ = refine.solve(
        base, basis, prior, None, [view], [camera], face, options
    )
    for name, group in (("upper", at[upper]), ("lower", at[~upper])):
        image = face.project(moved[group], camera)
        goal, normal = refine.nearest(image, traces[f"{name}_out"])
        miss = ((image - goal) * normal).sum(1) / camera[3]
        print(f"Smile {name} border: mean {abs(miss).mean():.2f} mm", flush=True)
    for name, arc in zip(("upper", "lower"), view["arcs"]):
        trace, _, surface, inside = arc
        m = outline.match(surface, moved, camera, face, trace, inside=inside)
        miss = abs(m["distance"]).mean() / camera[3]
        print(f"Smile {name} edge: mean {miss:.2f} mm, missed {m['missed']}")
    out = moved[:LINING] - posed[:LINING]
    # The lips press together at the corners. Draw the bag back out of sight.
    for k in (60, 64):
        gap = np.linalg.norm(posed[SKIN:LINING] - posed[marks[k]], axis=1)
        out[SKIN:, 2] -= 2.2 * smooth(11, 3, gap)
    print("Smile field: largest", np.linalg.norm(out, axis=1).max().round(2), "mm")
    print("Smile camera", camera.round(2), flush=True)
    return out, camera
