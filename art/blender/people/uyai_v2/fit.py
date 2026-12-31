"""Uyai's head, second version: the present head bent on to the traced turnaround.

Millimetres, X to her left, Y up, Z forward, from the middle of the eyes. The
neck below the jaw does not move, so the body, the cloth and the clips stay.

    PEOPLE_SOURCES=<downloads> python fit.py <work> <run> --three 25 --side 86

<work> is her folder outside Git, out/art/uyai-real/v2. It holds v1anchors.npz,
her present head as present.py wrote it, and takes one folder for each run.

Until feat/art-elders is merged, PEOPLE_SHARED names a checkout of its
art/blender/people, for face, refine, outline, soft and sculpt as they are there.
"""

import argparse
import json
import os
import sys
import tomllib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, os.environ.get("PEOPLE_SHARED") or str(HERE.parent))
import bases
import face
import outline
import refine
import soft
from sculpt import smooth

SKIN = 11248
VIEWS = ("front", "three", "side")
WEIGHT = {k: w for keys, w in refine.MARKS for k in keys}
WEIGHT.update({k: 0.5 for k in range(73, 81)})
TRUST = {"front": 1.0, "three": 0.8, "side": 0.6}
# Drawn lines that are shading and not an edge of the form: the side of a low
# wing and the underside of the tip do not turn away from the eye, so no
# outline of the model can be laid on them. The widest point of each front
# wing is used as a mark instead.
SHADING = {"front": ("wing_right", "wing_left", "tip"), "three": ("wing_near", "tip")}
WING = 2.0
# Child forms of the nose, in millimetres: the tip, the lobe under it and
# its two sides swell, the wings fill, each nostril closes by this share,
# and the sides of the bridge rise.
TIP, LOBE, WINGS, NOSTRIL, BRIDGE = 2.0, 1.2, 1.2, 0.7, 3.0
# The fat of a small child's face: the cheek under the eye, the cheek beside
# the mouth, the forehead over each brow and the floor under the jaw.
CHEEK, JOWL, BROW, UNDER = 3.0, 1.5, 1.5, 0.8
# An eye is about 22 mm from front to back at four. Her present ones are
# larger than a grown woman's.
EYE = 11.2
# The game's eye has a clear dome this far in front of its ball (CORNEA_RISE
# of her profile, in millimetres). The drawn profile shows the dome, so the
# ball sits this far behind it.
CORNEA = 0.56
# Millimetres along the normal for each row of skin out from the lid margin:
# the fold of the upper lid with the full lid over it, and the pad of the
# lower lid with the crease under it.
UPPER = (0.0, 0.25, 0.3, 0.0, -1.5, 0.9, 0.9, 0.7, 0.35)
LOWER = (0.0, 0.35, 0.5, 0.35, 0.0, -0.35, -0.15, 0.0, 0.0)
# The full lid hangs this far down over its fold, row by row, so that the
# fold is a line and not a hollow.
HANG = (0.0, 0.0, 0.0, 0.0, 0.0, 0.7, 0.4, 0.0, 0.0)
# The share by which each nostril closes once the face is faired: across it,
# and along it.
SLIT = (0.3, 0.1)
# The front drawing and the three-quarter one disagree on how wide the eyes
# are. The weight of the three-quarter one where the ends of the lids are set.
ENDS = 0.85
# What a move of a corner costs across, up and in depth. Depth is dearer,
# because two drawings a millimetre apart ask for two of it.
DEPTH = (0.1, 0.1, 0.8)
LIDS = (((1963, 609), 36, 39), ((4163, 2850), 45, 42))
# The lining of the mouth, among the points of the head, and how far behind
# the skin it stays when seen from the front, in millimetres. In her present
# head it is nowhere nearer than 2.9.
MOUTH = (11248, 13294)
CLEAR = 2.0
# Caliper sizes for girls of 3.5 to 4.5 years, 5th to 95th percentile (Snyder
# and others, 1977), and the outer corners of the eyes from the 3 to 5 year
# girls of the 2012 orbital study, mean and two deviations.
SPANS = (
    ("Crown to chin", "y", 164, 183),
    ("Head breadth", "x", 126, 144),
    ("Glabella to back", "z", 165, 183),
    ("Malar breadth", "x", 103, 119),
    ("Mouth", "x", 27, 39),
    ("Outer canthi", "x", 68, 82.4),
)


def spans(p, lm):
    values = (
        p[:SKIN, 1].max() - p[lm[8], 1],
        p[8482, 0] - p[8207, 0],
        p[1398, 2] - p[10270, 2],
        p[3850, 0] - p[1641, 0],
        p[lm[54], 0] - p[lm[48], 0],
        p[lm[45], 0] - p[lm[36], 0],
    )
    return {
        name: [round(float(v), 1), lo, hi]
        for (name, _, lo, hi), v in zip(SPANS, values)
    }


def before_ears(points):
    """The skin in front of the ears and over them, which the drawing shows as face."""
    x, y, z = points[:SKIN].T
    return (abs(x) < 59) | (z > -53) | (y > 18)


def build_views(config, lm, faces, base):
    """Arcs, marks and lid loops of each view, as refine.solve reads them."""
    keep = np.zeros(SKIN, bool)
    keep[:9409] = True
    # The ears have outlines of their own. Keep them off the jaw.
    keep &= before_ears(base)
    skin = outline.Surface(faces[:11144], keep)
    whole = outline.Surface(faces[:11144], np.ones(SKIN, bool))
    out = []
    for name in VIEWS:
        left, top, w, h = config["views"][name]
        inside = (left + w * 0.61, top + h * 0.61)
        arcs = [
            (np.array(a, float), 1.0)
            for key, a in config["outlines"][name].items()
            if key not in SHADING.get(name, ())
        ]
        if name in config["outlines"]["scalp"]:
            # Guessed under the hair, so it counts for less.
            arcs.append(
                (np.array(config["outlines"]["scalp"][name], float), 0.4, whole, inside)
            )
        marks = [
            (lm[int(k)], *xy, WEIGHT[int(k)] * TRUST[name])
            for k, xy in config["marks"][name].items()
            if int(k) in WEIGHT
        ]
        if name == "front":
            right = np.array(config["outlines"][name]["wing_right"], float)
            left = np.array(config["outlines"][name]["wing_left"], float)
            marks.append((lm[68], *right[right[:, 0].argmin()], WING))
            marks.append((lm[69], *left[left[:, 0].argmax()], WING))
        if name == "side":
            # The widest point of the wing sits a little in front of the
            # back of its drawn crease, three fifths of the way down it.
            crease = np.array(config["shown"]["side wing"], float)
            back, top, low = crease[:, 0].min(), crease[:, 1].min(), crease[:, 1].max()
            marks.append(
                (
                    lm[68],
                    back + 3.0 * config["views"]["scale"],
                    top + 0.62 * (low - top),
                    1.2,
                )
            )
        loops = []
        for start, trace in config["outlines"]["lids"].get(name, {}).values():
            closed = np.array([*trace, trace[0]], float)
            loops.append((refine.loop(faces[:11144], *start), closed, 1.6))
        out.append(
            {
                "inside": inside,
                "arcs": arcs,
                "marks": marks,
                "loops": loops,
                "surface": skin,
            }
        )
    return out, skin


def bend(base, surface, views, cameras, options):
    return bend_held(
        base, surface, views, cameras, options, options.get("held", (None, None, None))
    )


def bend_held(base, surface, views, cameras, options, held):
    """One smooth symmetric field. The neck and the back of the skull hold."""
    marked = {int(m[0]) for v in views for m in v["marks"]}
    marked |= {int(i) for v in views for row in v["loops"] for i in row[0]}
    marked = sorted(marked)
    near = base[marked] * (
        np.where(base[marked, :1] < 0, -1, 1) * [1, 0, 0] + [0, 1, 1]
    )
    front = base[:9409]
    pool = np.vstack((near, front[front[:, 0] >= -0.01]))
    chosen = pool[refine.spread(pool, options["controls"], [0])]
    rest = base[9409:SKIN]
    rest = rest[rest[:, 0] >= -0.01]
    field = refine.Field(
        np.vstack((chosen, rest[refine.spread(rest, options["rest"], [0])]))
    )
    n = len(field.half)
    y, z = field.half[:, 1], field.half[:, 2]
    stay = options["hold"] + options["neck"] * smooth(-82, -97, y)
    stay = stay + options["anchor"] * np.clip((-100 - z) / 30, 0, 1) * smooth(75, 45, y)
    rows = np.zeros((6 * n, 3 * n))
    for k, energy in enumerate(field.smoothness()):
        at = slice(k * n, (k + 1) * n)
        rows[at, at] = energy * options["bend"]
        own = stay + (options["depth"] if k == 2 else 0)
        if k == 0:
            own = np.where(field.middle, 100, own)
        rows[(3 + k) * n : (4 + k) * n, at] = np.diag(own)
    weights = field.weights(base)
    basis = np.zeros((len(base), 3, 3 * n))
    for k in range(3):
        basis[:, k, k * n : (k + 1) * n] = weights[:, k]
    prior = rows, np.zeros(len(rows))
    stiff = np.tile(np.array(options["camera"], float), (len(views), 1))
    for i, angle in enumerate(held):
        if angle is not None:
            stiff[i, 0] = 400.0
    return solve_each(base, basis, prior, surface, views, cameras, options, stiff)[1:]


def solve_each(base, basis, prior, surface, views, cameras, options, stiff):
    """refine.solve, with a stiffness of its own for each camera."""
    count = basis.shape[2]
    total = count + 6 * len(views)
    x = np.zeros(count)
    first, cameras = np.array(cameras, float), np.array(cameras, float)
    moved = base
    for step in range(options["steps"]):
        left, right = [np.pad(prior[0], ((0, 0), (0, total - count)))], []
        right.append(prior[1] - prior[0] @ x)
        reach = np.interp(step, (0, options["steps"] / 2), (50, 14))
        for i, view in enumerate(views):
            cam, column = cameras[i], count + 6 * i
            for trace, weight, *own in view["arcs"]:
                sheet, inside = own or (surface, view["inside"])
                m = outline.match(
                    sheet, moved, cam, face, trace, inside=inside, reach=reach
                )
                if not len(m["goal"]):
                    continue
                a, b = m["edge"].T
                _, full = refine.observe(
                    (basis[a] + basis[b]) / 2,
                    (moved[a] + moved[b]) / 2,
                    cam,
                    face,
                    column,
                    total,
                )
                d = m["distance"]
                w = weight / cam[3]
                w = w / np.sqrt(1 + (d / cam[3] / options["tolerance"]) ** 2)
                left.append(np.einsum("na,nab->nb", m["normal"], full) * w[:, None])
                right.append(-d * w)
            for v, trace, weight in view["loops"]:
                image, full = refine.observe(
                    basis[v], moved[v], cam, face, column, total
                )
                q, normal = refine.nearest(image, trace)
                w = weight / cam[3]
                left.append(np.einsum("na,nab->nb", normal, full) * w)
                right.append(((q - image) * normal).sum(1) * w)
            marks = np.array(view["marks"], float)
            v = marks[:, 0].astype(int)
            image, full = refine.observe(basis[v], moved[v], cam, face, column, total)
            w = marks[:, 3:] / cam[3]
            left.append((full * w[:, :, None]).reshape(-1, total))
            right.append(((marks[:, 1:3] - image) * w).ravel())
            block = np.zeros((6, total))
            block[:, column : column + 6] = np.diag(stiff[i])
            left.append(block)
            right.append(stiff[i] * (first[i] - cam))
        a, b = np.vstack(left), np.concatenate(right)
        change = np.linalg.solve(a.T @ a + 1e-6 * np.eye(total), a.T @ b)
        x += 0.8 * change[:count]
        cameras += 0.8 * change[count:].reshape(-1, 6)
        moved = base + basis @ x
    return x, moved, cameras


def forms(first):
    """Her present proportions, with the forms of the published average face.

    Her present nose is a wide wedge, and there are bags under her eyes. A
    bend keeps both. So the front of the face starts again from the average
    face of the published model, carried on to her by one loose plate, and the
    ears, the back of the head and the neck stay as they are.
    """
    neutral = np.asarray(face.V, float)[:SKIN]
    controls = neutral[refine.spread(neutral, 90, [0])]
    inverse = refine.plate(controls)
    rows = refine.spline(controls, inverse, neutral)
    values = np.linalg.solve(rows.T @ rows + 1e-6 * np.eye(90), rows.T @ first[:SKIN])
    carried = rows @ values
    _, y, z = first[:SKIN].T
    front = smooth(-48, -22, z) * smooth(-90, -78, y)
    gap = np.linalg.norm(carried - first[:SKIN], axis=1)
    print(
        "Average face on her proportions: differs from her present face by",
        gap[:9409].mean().round(2),
        "mm, most",
        gap.max().round(1),
        flush=True,
    )
    out = first.copy()
    out[:SKIN] += front[:, None] * (carried - first[:SKIN])
    face.mirror_skin(out)
    return out


def small_eyes(head):
    """Eyeballs of a four-year-old, with the front of each where it was.

    The lids lay on the larger ball. Each point of them goes back as far as
    the smaller ball falls away under it, and no farther than the drawn
    profile puts the outer corner.
    """
    out = head.copy()
    x, y, z = head[:SKIN].T
    for a, b in refine.GLOBES:
        centre, old = refine.ball(head[a:b])
        out[a:b] = centre + [0, 0, old - EYE] + (head[a:b] - centre) * EYE / old
        off = np.hypot(x - centre[0], y - centre[1])
        fall = EYE - np.sqrt(np.clip(EYE**2 - off**2, 0, None))
        fall -= old - np.sqrt(np.clip(old**2 - off**2, 0, None))
        was = np.linalg.norm(head[:SKIN] - centre, axis=1) - old
        near = smooth(9.0, 1.6, was) * smooth(centre[2] - 7, centre[2] + 1, z)
        out[:SKIN, 2] -= near * np.minimum(fall, 1.8)
    print("Eyeballs from", round(float(old), 2), "to", EYE, "mm", flush=True)
    return out


def dome(head):
    """Set each eyeball back by its clear dome, and the lids with it.

    The fit put the front of the ball on the drawn profile. What the drawing
    shows there is the dome. This comes after the fit, so that it cannot move
    it, and before the ends of the lids are set, which then allow for it.
    """
    out = head.copy()
    z = head[:SKIN, 2]
    for a, b in refine.GLOBES:
        centre, radius = refine.ball(head[a:b])
        out[a:b, 2] -= CORNEA
        gap = np.linalg.norm(head[:SKIN] - centre, axis=1) - radius
        out[:SKIN, 2] -= (
            CORNEA * smooth(9.0, 1.6, gap) * smooth(centre[2] - 7, centre[2] + 1, z)
        )
    return out


def sockets(head):
    """The lining of each eye socket, from the lid's edge on to the eyeball.

    The lining was made round her present, larger eyes. Where the lids reach
    past the smaller ball, at the outer corner, it is what the opening shows,
    so it runs from the edge of the lid straight on to the ball and lies just
    under the ball's surface everywhere else.
    """
    out = head.copy()
    lining = np.arange(13294, 14062)
    for a, b in refine.GLOBES:
        centre, radius = refine.ball(head[a:b])
        way = head[lining] - centre
        far = np.linalg.norm(way, axis=1)
        mine = far < radius + 14
        ids = lining[mine]
        near = head[:SKIN][np.linalg.norm(head[:SKIN] - centre, axis=1) < radius + 16]
        deep = smooth(0.3, 3.0, away(head[ids], near))[:, None]
        on = centre + way[mine] * ((radius - 0.3) / far[mine])[:, None]
        out[ids] = (1 - deep) * head[ids] + deep * on
    return out


def away(points, others):
    """Distance from each point to the nearest of the others."""
    out = np.empty(len(points))
    for at in range(0, len(points), 2000):
        out[at : at + 2000] = np.linalg.norm(
            points[at : at + 2000, None] - others[None], axis=2
        ).min(1)
    return out


def normals(p, faces):
    n = np.zeros_like(p)
    for f in faces:
        n[f] += np.cross(p[f[2]] - p[f[0]], p[f[-1]] - p[f[1]])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def nostril(skin, out, q):
    """The wall of her left nostril, and its middle."""
    x, y, z = skin.T
    tip, base = q[30], q[33]
    box = np.flatnonzero(
        (x > 1.5) & (x < 15) & (y > base[1] - 3) & (y < tip[1] + 4) & (z > base[2] - 12)
    )
    middle = np.array([0.0, (tip[1] + base[1]) / 2, base[2] - 6])
    off = skin[box] - middle
    hole = box[
        (out[box] * off / np.linalg.norm(off, axis=1, keepdims=True)).sum(1) < -0.1
    ]
    return hole, skin[hole].mean(0)


def slits(skin, faces, lm):
    """Close each nostril a little, across it more than along it.

    The drawing's nostrils are slits under a round tip. This comes after the
    fairing, which opens a nostril again.
    """
    out = normals(skin, faces[:11144])
    if out[lm[30], 2] < 0:
        out = -out
    q = skin[lm]
    hole, centre = nostril(skin, out, q)
    # The long way, then across, then into the nose.
    axes = np.linalg.svd(skin[hole] - centre)[2]
    p = skin.copy()
    for side in (1, -1):
        flip = np.array([side, 1, 1])
        gap = (skin - centre * flip) * flip @ axes.T
        near = np.exp(-((away(skin, skin[hole] * flip) / 1.5) ** 2))
        # Not below the nose, where it would sharpen the columns of the lip.
        near *= smooth(q[33, 1] - 1.5, q[33, 1] + 2.5, skin[:, 1])
        shift = gap[:, :2] * [SLIT[1], SLIT[0]] @ axes[:2]
        p -= near[:, None] * shift * flip
    was, now = (np.ptp((s[hole] - centre) @ axes.T, axis=0) for s in (skin, p))
    print(
        "Nostril wall, long way and across, mm:",
        was[:2].round(2).tolist(),
        "to",
        now[:2].round(2).tolist(),
        flush=True,
    )
    return p


def child(skin, faces, lm):
    """What the average face lacks at four: a full upper lid and full lips.

    The average face is a grown one. Its upper lid sinks under the brow, and
    its lips are thin. Hers are neither in the drawing.
    """
    p = skin.copy()
    x, y, z = skin.T
    u = abs(x)
    q = skin[lm]
    out = normals(skin, faces[:11144])
    if out[lm[30], 2] < 0:
        out = -out
    for start, outer, inner in LIDS:
        loop = refine.loop(faces[:11144], *start)
        ends = q[[outer, inner]]
        line = np.interp(skin[:, 0], *ends[np.argsort(ends[:, 0])][:, :2].T)
        upper = loop[skin[loop, 1] > line[loop] + 0.3]
        d = away(skin, skin[upper])
        lift = smooth(2.5, 6.5, d) * smooth(19, 9, d) * smooth(0, 3, y - line)
        lift *= (
            smooth(8, 14, u) * smooth(52, 44, u) * (np.sign(x) == np.sign(ends[0, 0]))
        )
        p[:, 2] += 2.4 * lift
    # Her nose in the drawing is a round ball between two thick wings, with
    # small nostrils and a low wide bridge. The average nose has a narrow
    # tip, open nostrils and a ridge.
    tip, base = q[30], q[33]
    p += (
        out
        * (TIP * np.exp(-((away(skin, (tip + [0, -1.0, -1.0])[None]) / 7.5) ** 2)))[
            :, None
        ]
    )
    under = (tip + base) / 2 + [0, 0.5, 1.0]
    p += out * (LOBE * np.exp(-((away(skin, under[None]) / 4.5) ** 2)))[:, None]
    for side in (1, -1):
        beside = tip + [6.5 * side, -2.0, -5.0]
        p += out * (LOBE * np.exp(-((away(skin, beside[None]) / 5.0) ** 2)))[:, None]
        wing = q[69] * [side, 1, 1] + [-1.5 * side, 1.0, 2.0]
        p += out * (WINGS * np.exp(-((away(skin, wing[None]) / 5.5) ** 2)))[:, None]
    _, centre = nostril(skin, out, q)
    for side in (1, -1):
        gap = skin - centre * [side, 1, 1]
        # Not below the nose, where it would sharpen the columns of the lip.
        p -= (
            NOSTRIL
            * gap
            * (
                np.exp(-((np.linalg.norm(gap, axis=1) / 6.0) ** 4))
                * smooth(base[1] - 1.5, base[1] + 2.5, y)
            )[:, None]
        )
    p[:, 2] += (
        BRIDGE * smooth(-24, -15, y) * smooth(7, -1, y) * np.exp(-(((u - 9) / 5) ** 2))
    )
    # Fat. The cheek comes forward under the eye and beside the mouth, and
    # leaves the corner of the mouth tucked into it. The drawing keeps the
    # outline, so none of this may widen the face.
    ahead = smooth(-45, -25, z)
    cheek = np.exp(-(((u - 27) / 13) ** 2) - ((y + 27) / 14) ** 2) * smooth(13, 20, u)
    jowl = np.exp(-(((u - 28) / 11) ** 2) - ((y + 46) / 10) ** 2)
    # And no furrow from the corner of the mouth down beside the chin.
    jowl += 0.7 * np.exp(-(((u - 17) / 9) ** 2) - ((y + 62) / 8) ** 2)
    p[:, 2] += (CHEEK * cheek + JOWL * jowl) * ahead
    p[:, 0] += np.sign(x) * 0.35 * JOWL * jowl * ahead
    brow = np.exp(-(((u - 24) / 17) ** 2) - ((y - 40) / 16) ** 2)
    p += out * (BROW * brow * smooth(-40, -10, z))[:, None]
    chin = q[8]
    floor = np.exp(-(((u - 12) / 14) ** 2) - ((z - chin[2] + 20) / 14) ** 2)
    floor *= smooth(-97, -88, y) * smooth(chin[1] + 8, chin[1] + 1, y)
    p[:, 1] -= UNDER * floor
    print("Nostril centre", centre.round(1), flush=True)
    edge = q[48:60, :2]
    inside = outline.within(skin[:, :2], edge) & (z > q[48, 2] - 5)
    ids = np.flatnonzero(inside)
    to_edge = np.linalg.norm(
        refine.nearest(skin[ids, :2], np.vstack((edge, edge[:1])))[0] - skin[ids, :2],
        axis=1,
    )
    seam = q[[48, 60, 61, 62, 63, 64, 54], :2]
    to_seam = np.linalg.norm(
        refine.nearest(skin[ids, :2], seam)[0] - skin[ids, :2], axis=1
    )
    across = to_edge / (to_edge + to_seam + 1e-6)
    above = skin[ids, 1] > np.interp(skin[ids, 0], seam[:, 0], seam[:, 1])
    half = (q[54, 0] - q[48, 0]) / 2
    full = np.sin(np.pi * across) ** 0.8 * np.sqrt(
        np.clip(1 - (skin[ids, 0] / half) ** 2, 0, 1)
    )
    p[ids] += out[ids] * (np.where(above, 0.9, 1.4) * full)[:, None]
    size = np.linalg.norm(p - skin, axis=1)
    print(
        "Child forms: largest",
        size.max().round(2),
        "mm; lip points",
        len(ids),
        flush=True,
    )
    return p


def relief(skin, q):
    """Millimetres along the normal for the relief of the lips.

    The profile already holds the middle of both lips, so the middle stays
    and the forms either side of it are cut: the bead of the upper lip, the
    groove and the two columns over it, the edge of the red, the roll of the
    lower lip with the hollow under it, and the corners with the short fold
    that rises from each.
    """
    x, y, z = skin.T
    u = abs(x)
    top, seam, low, base = q[51, 1], q[62, 1], q[57, 1], q[33, 1]
    half = q[54, 0]

    def spot(cu, cy, su, sy):
        return np.exp(-(((u - cu) / su) ** 2) - ((y - cy) / sy) ** 2)

    add = -0.45 * spot(0.33 * half, 0.35 * top + 0.65 * seam, 0.14 * half, 2.2)
    add += 0.3 * spot(0.6 * half, 0.5 * (top + seam) - 0.5, 0.2 * half, 2.0)
    edge = q[48:55, :2]
    gap = np.linalg.norm(refine.nearest(skin[:, :2], edge)[0] - skin[:, :2], axis=1)
    over = y > np.interp(x, edge[:, 0], edge[:, 1])
    inner = smooth(half, half - 6, u)
    add += 0.5 * np.exp(-((gap / 0.8) ** 2)) * inner
    add -= 0.4 * np.exp(-(((gap - 2.0) / 1.2) ** 2)) * over * inner
    red = ~over & (
        y
        > np.interp(
            x, q[[48, 60, 61, 62, 63, 64, 54], 0], q[[48, 60, 61, 62, 63, 64, 54], 1]
        )
    )
    add += 0.3 * np.exp(-(((gap - 1.6) / 1.2) ** 2)) * red * inner * smooth(1.5, 4.0, u)
    t = np.clip((base - y) / (base - top), 0, 1)
    between = smooth(top - 0.5, top + 1.5, y) * smooth(base + 0.5, base - 1.5, y)
    wide = 2.2 + 1.8 * t
    add -= 0.3 * np.exp(-((u / (0.8 * wide)) ** 2)) * between
    add += 0.15 * np.exp(-(((u - wide) / 1.6) ** 2)) * between
    add += 0.8 * spot(0.42 * half, 0.5 * (seam + low), 0.22 * half, 2.6)
    add -= 0.9 * spot(0.5 * half, low - 3.5, 0.3 * half, 2.6)
    add -= 0.35 * spot(0, low - 3.5, 0.25 * half, 2.6)
    add -= 0.4 * spot(half + 1.0, q[48, 1] + 0.5, 2.8, 2.8)
    # The cheek hangs over the corner, with a short soft fold rising from it.
    rise = np.clip((y - q[48, 1]) / 8.0, 0, 1)
    add -= (
        0.45
        * (1 - rise)
        * np.exp(-(((u - half - 1.0 - 1.8 * rise) / 1.6) ** 2))
        * smooth(q[48, 1] - 2.0, q[48, 1], y)
        * smooth(q[48, 1] + 9.0, q[48, 1] + 6.0, y)
    )
    return add * smooth(q[48, 2] - 9, q[48, 2] - 3, z) * smooth(half + 12, half + 6, u)


def details(skin, faces, lm):
    """What the fairing would take out again: the lids' folds and the lips' relief."""
    out = normals(skin, faces[:11144])
    if out[lm[30], 2] < 0:
        out = -out
    q = skin[lm]
    add = relief(skin, q)
    down = np.zeros(len(skin))
    for start, outer, inner in LIDS:
        loop = refine.loop(faces[:11144], *start)
        ends = q[[inner, outer]]
        span = ends[1, 0] - ends[0, 0]
        for k, ring in enumerate(soft.rings(faces[:11144], skin, loop, len(UPPER))):
            t = np.clip((skin[ring, 0] - ends[0, 0]) / span, 0, 1)
            line = ends[0, 1] + (ends[1, 1] - ends[0, 1]) * t
            upper = skin[ring, 1] > line
            along = np.sin(np.pi * t) ** 0.7
            add[ring] += along * np.where(upper, UPPER[k], LOWER[k])
            down[ring] += along * upper * HANG[k]
    print("Details: largest", abs(add).max().round(2), "mm", flush=True)
    moved = skin + out * add[:, None]
    moved[:, 1] -= down
    return slits(moved, faces, lm)


def fair(skin, faces, lm):
    """Take out folds and lumps, and leave the long curves, the lids, the lips and the nose.

    A child of four has no fold from the nose to the mouth, no bag under the
    eye and no ridge over it. The second Laplacian flattens what bends
    quickly and keeps a full cheek full. Nothing below the seam moves.
    """
    p = skin.copy()
    x, y, z = p.T
    u = abs(x)
    q = p[lm]
    lids = np.concatenate(
        [refine.loop(faces[:11144], a, b) for a, b in ((1963, 609), (4163, 2850))]
    )
    lips = np.vstack(
        [
            q[48:68],
            (q[48:60] + np.roll(q[48:60], 1, 0)) / 2,
            (q[[48, *range(60, 65)]] + q[[60, *range(61, 65), 54]]) / 2,
        ]
    )
    keep = smooth(1.5, 5.0, away(p, p[lids]))
    keep *= smooth(2.5, 6.0, away(p, lips))
    keep *= smooth(8.0, 12.0, away(p, q[[30]]))
    keep *= smooth(5.0, 9.0, away(p, q[[33, 68, 69]]))
    keep *= smooth(-52, -42, z) + smooth(60, 80, y)
    keep = np.minimum(keep, 1) * smooth(-97, -91, y)
    # Where her present face and the average face disagree most, and where
    # the head meets the neck that may not move.
    under = smooth(48, 40, u) * smooth(-3, -8, y) * smooth(-30, -22, y)
    mouth = smooth(40, 30, u) * smooth(-20, -30, y) * smooth(-80, -70, y)
    brow = smooth(6, 12, y) * smooth(40, 30, y) * smooth(-30, -10, z)
    cheek = smooth(-60, -45, z) * smooth(-5, -20, z) * smooth(40, 20, y)
    neck = smooth(-60, -72, y)
    # A low wide bridge, with no wall between it and the corner of the eye.
    bridge = smooth(24, 16, u) * smooth(-17, -11, y) * smooth(16, 8, y)
    strong = np.clip(under + mouth + brow + cheek + neck + bridge, 0, 1)
    a, b = np.array([(i, j) for f in faces[:11144] for i, j in zip(f, f[1:] + f[:1])]).T
    counts = np.maximum(1, np.bincount(a, minlength=len(p)))

    def lap(v):
        return np.column_stack(
            [np.bincount(a, c[b], minlength=len(p)) / counts - c for c in v.T]
        )

    for weight, turns in ((keep, 60), (keep * strong, 700)):
        for _ in range(turns):
            p -= 0.2 * weight[:, None] * lap(lap(p))
    size = np.linalg.norm(p - skin, axis=1)
    print(
        "Faired: largest",
        size.max().round(2),
        "mm, mean on the face",
        size[:9409].mean().round(2),
        flush=True,
    )
    return p


def ear_weights(skin, faces, lm):
    """How much each point belongs to her right ear: all on the flap, none 20 mm from it.

    The flap is where the skin has skin facing the other way within a few
    millimetres: the ear itself and the scalp it lies against.
    """
    out = normals(skin, faces[:11144])
    middle = skin[[lm[k] for k in (73, 75, 77, 79)]].mean(0)
    box = np.flatnonzero(np.linalg.norm(skin - middle, axis=1) < 40)
    gap = np.linalg.norm(skin[box][:, None] - skin[box][None], axis=2)
    thin = ((gap < 7.0) & (out[box] @ out[box].T < -0.3)).any(1)
    return smooth(20.0, 3.0, away(skin, skin[box[thin]])), middle


def ears(head, faces, lm, config, cameras):
    """Lay both ears on their traced edges, by one stretch and one shift.

    The bend is too smooth to move an ear by itself, and her present ears
    stand out more than the drawn ones, with the lobe too far back. Twelve
    numbers move her right ear, and her left one mirrors it.
    """
    skin = head[:SKIN]
    weight, middle = ear_weights(skin, faces, lm)
    pairs = face.mirror_pairs()
    flip = np.array([-1.0, 1.0, 1.0])
    basis = np.zeros((SKIN, 3, 12))
    for sign, w, at in ((1.0, weight, skin), (flip, weight[pairs], skin * flip)):
        for k in range(3):
            own = w * (sign if np.isscalar(sign) else sign[k])
            basis[:, k, 3 * k : 3 * k + 3] += own[:, None] * (at - middle)
            basis[:, k, 9 + k] += own
    sheet = outline.Surface(faces[:11144], np.maximum(weight, weight[pairs]) > 0.5)
    views = []
    for name in VIEWS:
        left, top, w, h = config["views"][name]
        inside = (left + w * 0.61, top + h * 0.61)
        views.append(
            {
                "inside": inside,
                "arcs": [
                    (np.array(arc, float), 1.0, sheet, inside)
                    for key, arc in config["ears"].items()
                    if key.startswith(name)
                ],
                "marks": [
                    (lm[int(k)], *xy, 0.6)
                    for k, xy in config["marks"][name].items()
                    if int(k) >= 73
                ],
                "loops": [],
            }
        )

    def gaps(points, say=False):
        out = []
        for name, view, camera in zip(VIEWS, views, cameras):
            for trace, _, _, inside in view["arcs"]:
                m = outline.match(sheet, points, camera, face, trace, inside=inside)
                out.append(abs(m["distance"]) / camera[3])
                if say:
                    print(
                        f"Ear edge {name:5} mean {out[-1].mean():5.2f} worst {out[-1].max():5.2f} mm, missed {m['missed']} of {m['missed'] + len(out[-1])}",
                        flush=True,
                    )
        return np.concatenate(out)

    before = gaps(skin)
    prior = np.diag([30.0] * 9 + [0.05] * 3), np.zeros(12)
    options = {"steps": 10, "tolerance": 3.0}
    x, moved, _ = solve_each(
        skin, basis, prior, sheet, views, cameras, options, np.full((3, 6), 1e4)
    )
    after = gaps(moved, say=True)
    print(
        "Ears: edges from mean",
        before.mean().round(2),
        "worst",
        before.max().round(2),
        "to mean",
        after.mean().round(2),
        "worst",
        after.max().round(2),
        "mm; stretch",
        (np.eye(3) + x[:9].reshape(3, 3)).round(3).tolist(),
        "shift",
        x[9:].round(2).tolist(),
        flush=True,
    )
    out = head.copy()
    out[:SKIN] = moved
    return out


def cast(points, tris, camera, pixels):
    """The point of the skin that each pixel of one view shows."""
    turned = points @ face.rotation(*camera[:3]).T
    image = face.project(points, camera)
    a, b, c = (image[tris[:, k]] for k in range(3))
    v0, v1 = b - a, c - a
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    den = np.where(abs(den) < 1e-9, np.inf, den)
    out = []
    for pixel in np.asarray(pixels, float):
        v2 = pixel - a
        s = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
        t = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
        hit = np.flatnonzero((s >= 0) & (t >= 0) & (s + t <= 1))
        if not len(hit):
            continue
        share = np.column_stack((1 - s[hit] - t[hit], s[hit], t[hit]))
        k = (turned[tris[hit], 2] * share).sum(1).argmax()
        out.append((points[tris[hit[k]]] * share[k][:, None]).sum(0))
    return np.array(out)


def hairline(head, faces, config, cameras, lm):
    """The drawn hairline as one line on the skin, from ear to ear.

    Each view is used where it looks straight at the skin: the front view
    for the forehead, the three-quarter view for the temple and its corner,
    and the profile for the hair in front of the ear. Her left side mirrors
    her right.
    """
    skin = head[:SKIN]
    tris = outline.triangles(faces[:11144])
    front, three, side = (
        cast(skin, tris, camera, config["hairline"][name])
        for name, camera in zip(VIEWS, cameras)
    )
    flip = np.array([-1.0, 1.0, 1.0])

    def turn(points):
        # Degrees round the forehead: 0 at her right temple, 90 at the top.
        return np.degrees(np.arctan2(points[:, 1] - 10, -points[:, 0]))

    def at(points, angles):
        order = np.argsort(turn(points))
        return np.column_stack(
            [np.interp(angles, turn(points)[order], points[order, k]) for k in range(3)]
        )

    near = three[: three[:, 1].argmax() + 1]
    angles = np.arange(turn(side).min(), 90.01, 1.5)
    brow = (
        at(front[front[:, 0] <= 0], angles) + at(front[front[:, 0] >= 0] * flip, angles)
    ) / 2
    first = turn(near).min()
    temple = smooth(first, first + 8, angles)[:, None]
    top = smooth(30, 60, angles)[:, None]
    right = (1 - top) * ((1 - temple) * at(side, angles) + temple * at(near, angles))
    right += top * brow
    line = np.vstack((right, right[-2::-1] * flip))

    def apart(points, others, keep):
        gap = np.linalg.norm(soft.nearest(points, others)[0] - points, axis=1)[keep]
        return [float(gap.mean().round(1)), float(gap.max().round(1))]

    agree = {
        "forehead, front and three-quarter": apart(
            three, front, abs(three[:, 0]) <= 35
        ),
        "temple, three-quarter and profile": apart(
            side, near, (side[:, 0] < -35) & (side[:, 1] > near[0, 1])
        ),
        "temple, three-quarter and front": apart(front, near, front[:, 0] < -35),
    }
    for _ in range(3):
        line[1:-1] = (line[:-2] + 2 * line[1:-1] + line[2:]) / 4
    out = normals(skin, faces[:11144])
    if out[lm[30], 2] < 0:
        out = -out
    near = np.array([np.linalg.norm(skin - point, axis=1).argmin() for point in line])
    line += out[near] * ((skin[near] - line) * out[near]).sum(1, keepdims=True)
    middle = line[abs(line[:, 0]).argmin()]
    print(
        "Hairline: at the middle",
        middle[1].round(1),
        "mm above the eyes and",
        (middle[1] - skin[[lm[19], lm[24]], 1].mean()).round(1),
        "above the brows. Views apart, mean and worst in mm:",
        agree,
        flush=True,
    )
    return line


def brows(head, faces, config, camera, lm):
    """The top edge of each drawn brow, as it lies on the skin in the front view.

    Ten points in the order of her brow landmarks: five from the tail of her
    right brow to its inner end, then five from the inner end of her left
    brow to its tail. The two brows are as they are drawn, not mirrored.
    """
    skin = head[:SKIN]
    tris = outline.triangles(faces[:11144])
    out = []
    for name in ("front brow_right", "front brow_left"):
        line = np.array(config["shown"][name], float)
        along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        steps = np.linspace(0, along[-1], 5)
        marks = np.column_stack([np.interp(steps, along, line[:, k]) for k in (0, 1)])
        points = cast(skin, tris, camera, marks)
        if len(points) != 5:
            raise ValueError(f"The line {name} leaves the head")
        out.append(points)
    out = np.vstack(out)
    print(
        "Brows: the drawn top edge is above her brow landmarks by",
        (out[[2, 7], 1] - skin[[lm[19], lm[24]], 1]).round(1),
        "mm, right and left",
        flush=True,
    )
    return out


def seal(skin, lm):
    """Bring the inner margins of the two lips into contact, as her present head does.

    The drawn lip lines leave them a fifth of a millimetre apart, and the
    teeth show through that as a pale line.
    """
    a = skin[np.array(lm)[60:68]]
    inner = (a[:5] + a[[0, 7, 6, 5, 4]]) / 2
    x, y, z = skin.T
    seam = np.interp(x, inner[:, 0], inner[:, 1])
    depth = np.interp(x, inner[:, 0], inner[:, 2])
    band = smooth(3.0, 0.45, abs(y - seam)) * smooth(3.0, 0.8, abs(z - depth))
    out = skin.copy()
    out[:, 1] -= 0.98 * (y - seam) * band * smooth(21, 14, abs(x))
    return out


def behind(head, faces, ids):
    """How far each point lies behind the skin that the front view shows over it."""
    skin = head[:SKIN]
    tris = outline.triangles(faces[:11144])
    box = head[ids]
    corners = skin[tris]
    near = (
        (corners[:, :, 0].max(1) > box[:, 0].min() - 1)
        & (corners[:, :, 0].min(1) < box[:, 0].max() + 1)
        & (corners[:, :, 1].max(1) > box[:, 1].min() - 1)
        & (corners[:, :, 1].min(1) < box[:, 1].max() + 1)
    )
    a, b, c = (skin[tris[near][:, k]] for k in range(3))
    v0, v1 = (b - a)[:, :2], (c - a)[:, :2]
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    den = np.where(abs(den) < 1e-9, np.inf, den)
    out = np.full(len(ids), np.inf)
    for k, point in enumerate(box):
        v2 = point[:2] - a[:, :2]
        s = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
        t = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
        hit = (s >= 0) & (t >= 0) & (s + t <= 1)
        if hit.any():
            front = a[hit, 2] + s[hit] * (b - a)[hit, 2] + t[hit] * (c - a)[hit, 2]
            out[k] = front.max() - point[2]
    return out


def tuck(head, faces):
    """Keep the lining of the mouth behind the skin.

    The lining follows the skin near it. Under the wings of the smaller nose
    the lip is thinner than it was, and the pocket over the upper gum came
    out through it as two dark marks.
    """
    ids = np.arange(*MOUTH)
    push = np.maximum(0, CLEAR - behind(head, faces, ids))
    # Spread each push over the lining round it, so that no point stands
    # out of its neighbours.
    index = {int(i): k for k, i in enumerate(ids)}
    pairs = np.array(
        [
            (index[i], index[j])
            for q in faces[11144:14034]
            for i, j in zip(q, q[1:] + q[:1], strict=True)
            if i in index and j in index
        ]
    )
    count = np.maximum(1, np.bincount(pairs[:, 0], minlength=len(ids)))
    for _ in range(6):
        mean = np.bincount(pairs[:, 0], push[pairs[:, 1]], minlength=len(ids)) / count
        push = np.maximum(push, 0.7 * mean)
    out = head.copy()
    out[ids, 2] -= push
    print(
        "Mouth lining: moved back",
        int((push > 0.01).sum()),
        "points, by up to",
        push.max().round(2),
        "mm. Nearest to the skin now",
        behind(out, faces, ids).min().round(2),
        "mm, and the teeth and gums",
        behind(out, faces, np.arange(14062, 21451)).min().round(2),
        flush=True,
    )
    return out


def shares(head, lm, faces, camera):
    """What the front view shows of the lower face and of the eyes, as ratios."""
    skin = head[:SKIN]
    image = face.project(skin, camera)
    x, _, z = skin.T
    eye = np.mean(
        [
            face.project(refine.ball(head[a:b])[0][None], camera)[0, 1]
            for a, b in refine.GLOBES
        ]
    )
    chin = image[(abs(x) < 15) & (z > -30), 1].max()
    top = image[:, 1].min()
    width = [
        np.ptp(image[refine.loop(faces[:11144], *start), 0]) for start, _, _ in LIDS
    ]
    across = np.ptp(image[(abs(image[:, 1] - eye) < 4) & before_ears(skin), 0])
    return {
        "Eye line above the chin, of the head's height": round(
            float((chin - eye) / (chin - top)), 3
        ),
        "Nose base to chin, of eyes to chin": round(
            float((chin - image[lm[33], 1]) / (chin - eye)), 3
        ),
        "Eye opening, of the face's width at the eyes": round(
            float(np.mean(width) / across), 3
        ),
        "Eye openings, px": [round(float(w), 1) for w in width],
        "Face at the eyes, px": round(float(across), 1),
    }


def corners(head, faces, config, cameras):
    """Each eye opens as wide as it is drawn.

    A lid margin lies on its traced line, but its two end points may sit
    anywhere along the line, and they stop short of the drawn corners. The
    front drawing and the three-quarter one do not agree on where the corners
    are, and her two eyes are not drawn alike. So the outer corners take the
    one place that suits all four drawn eyes best, and the inner corners
    theirs, with the three-quarter drawing at the weight ENDS.
    """
    skin = head[:SKIN]
    turned = {
        line["lid"]: line["three"] for line in config["soft"]["line"] if "lid" in line
    }
    asked, spots = {"outer": [], "inner": []}, {}
    for (start, _, _), key in zip(LIDS, ("right", "left")):
        loop = refine.loop(faces[:11144], *start)
        side = -1 if key == "right" else 1
        front = face.project(skin[loop], cameras[0])
        # Her right eye's outer corner is the left end of it in the picture.
        ends = {
            "outer" if side < 0 else "inner": (int(front[:, 0].argmin()), np.argmin),
            "inner" if side < 0 else "outer": (int(front[:, 0].argmax()), np.argmax),
        }
        traces = ((0, config["outlines"]["lids"]["front"][key][1], 1.0),)
        traces += ((1, turned[key], ENDS),)
        for view, trace, weight in traces:
            trace = np.array(trace, float)
            image = face.project(skin[loop], cameras[view])
            across = face.rotation(*cameras[view][:3])[:2] * [side, 1, 1]
            for kind, (at, end) in ends.items():
                gap = (trace[end(trace[:, 0])] - image[at]) * [1, -1]
                asked[kind].append((weight * across, weight * gap / cameras[view][3]))
                if side > 0:
                    spots[kind] = skin[loop[at]]
    field = np.zeros((SKIN, 3))
    for kind, rows in asked.items():
        a = np.vstack([row for row, _ in rows])
        b = np.concatenate([gap for _, gap in rows])
        move = np.linalg.solve(a.T @ a + np.diag(DEPTH), a.T @ b)
        print(
            "Eye corners,", kind, "moved by", move.round(2).tolist(), "mm", flush=True
        )
        for side in (1, -1):
            flip = np.array([side, 1, 1])
            gap = np.linalg.norm(skin - spots[kind] * flip, axis=1)
            field += np.exp(-((gap / 3.5) ** 2))[:, None] * move * flip
    out = head.copy()
    out[:SKIN] += field
    return out


def pinned(raw, moved):
    """Nothing below the jaw moves. The seam with the body starts at -97."""
    w = smooth(-97, -84, raw[:, 1])
    return raw + w[:, None] * (moved - raw)


def report(head, config, views, cameras, surface):
    rows = {}
    for i, (name, view) in enumerate(zip(VIEWS, views)):
        names = [k for k in config["outlines"][name] if k not in SHADING.get(name, ())]
        names += ["scalp"] if len(view["arcs"]) > len(names) else []
        for arc, (trace, _, *own) in zip(names, view["arcs"]):
            sheet, inside = own or (surface, view["inside"])
            m = outline.match(
                sheet, head[:SKIN], cameras[i], face, trace, inside=inside
            )
            d = m["distance"] / cameras[i][3]
            if not len(d):
                rows[f"{name} {arc}"] = [None, None, m["missed"]]
                continue
            rows[f"{name} {arc}"] = [
                round(float(abs(d).mean()), 2),
                round(float(d[abs(d).argmax()]), 2),
                m["missed"],
                len(d),
            ]
            print(
                f"Outline {name:5} {arc:10} mean {rows[f'{name} {arc}'][0]:5.2f} worst {rows[f'{name} {arc}'][1]:6.2f} mm, missed {m['missed']} of {m['missed'] + len(d)}",
                flush=True,
            )
        for (verts, trace, _), key in zip(
            view["loops"], config["outlines"]["lids"].get(name, {})
        ):
            image = face.project(head[verts], cameras[i])
            q, _ = refine.nearest(image, trace)
            d = np.linalg.norm(q - image, axis=1) / cameras[i][3]
            rows[f"{name} lid {key}"] = [
                round(float(d.mean()), 2),
                round(float(d.max()), 2),
            ]
            print(
                f"Lid     {name:5} {key:10} mean {d.mean():5.2f} worst {d.max():6.2f} mm",
                flush=True,
            )
    return rows


def marks_report(head, config, lm, cameras):
    out = {}
    for i, name in enumerate(VIEWS):
        marks = config["marks"][name]
        ids = [int(k) for k in marks]
        at = face.project(head[[lm[k] for k in ids]], cameras[i])
        d = (at - np.array(list(marks.values()))) / cameras[i][3]
        size = np.linalg.norm(d, axis=1)
        worst = np.argsort(-size)[:4]
        print(
            f"Marks {name:5} mean {size.mean():.2f} mm, worst",
            [(ids[k], d[k].round(1).tolist()) for k in worst],
            flush=True,
        )
        out[name] = {str(k): d[j].round(2).tolist() for j, k in enumerate(ids)}
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("work", type=Path)
    a.add_argument("run")
    a.add_argument("--bend", type=float)
    a.add_argument("--controls", type=int)
    a.add_argument("--coarse", type=float, default=2.0)
    a.add_argument(
        "--three", type=float, help="hold the three-quarter view at this angle"
    )
    a.add_argument("--side", type=float, help="hold the profile at this angle")
    a.add_argument(
        "--yaw", type=float, default=0.5, help="stiffness per degree when not held"
    )
    a.add_argument(
        "--present",
        action="store_true",
        help="bend her present face, and keep its forms",
    )
    args = a.parse_args()
    work = args.work.resolve()
    run = work / args.run
    run.mkdir(exist_ok=True)
    config = tomllib.loads((HERE / "fit.toml").read_text())
    source = np.load(work / "v1anchors.npz")
    lm = [int(i) for i in source["lm"]]
    faces = bases.topology()
    first = source["base"].astype(float)
    face.mirror_skin(first)
    views, surface = build_views(config, lm, faces, first)
    cameras = np.array(config["views"]["cameras"], float)
    held = [None, args.three, args.side]
    for i, angle in enumerate(held):
        if angle is not None:
            cameras[i, 0] = angle
    # Both globes alike, as the skin is.
    (a0, a1), (b0, b1) = refine.GLOBES
    gap = np.abs(first[a0:a1] - first[b0:b1] * [-1, 1, 1]).max()
    print("Globes differ by", gap.round(2), flush=True)
    if gap < 2.0:
        left = (first[a0:a1] + first[b0:b1] * [-1, 1, 1]) / 2
        first[a0:a1], first[b0:b1] = left, left * [-1, 1, 1]
    pupils = config["outlines"]["pupils"]
    print("Present head", spans(first, lm), flush=True)

    common = {"tolerance": 3.0, "hold": 0.03, "neck": 4.0, "anchor": 1.0, "depth": 0.08}
    # The whole proportions first, with few controls and a loose plate.
    coarse = dict(
        common,
        held=held,
        steps=10,
        camera=[args.yaw, 0.6, 1.0, 60, 0.1, 0.1],
        controls=60,
        rest=24,
        bend=args.coarse,
    )
    start = first if args.present else small_eyes(forms(first))
    skin, cameras = bend(start[:SKIN], surface, views, cameras, coarse)
    head = start.copy()
    head[:SKIN] = pinned(first[:SKIN], skin)
    face.mirror_skin(head)
    print(
        "After the coarse bend",
        spans(head, lm),
        "\ncameras",
        cameras.round(2).tolist(),
        flush=True,
    )
    seated = refine.seat_eyes(start, head, refine.GLOBES, pupils, cameras[0], face)

    fine = dict(
        common,
        held=held,
        steps=12,
        camera=[args.yaw, 1.0, 1.5, 60, 0.2, 0.2],
        controls=args.controls or config["outlines"]["controls"],
        rest=30,
        bend=args.bend or config["outlines"]["bend"],
    )
    skin, cameras = bend(seated[:SKIN], surface, views, cameras, fine)
    bent = seated.copy()
    bent[:SKIN] = pinned(first[:SKIN], skin)
    face.mirror_skin(bent)
    out = refine.seat_eyes(seated, bent, refine.GLOBES, pupils, cameras[0], face)
    if not args.present:
        # Soft forms, and then the outlines once more, so that a fuller
        # cheek cannot push the face off its drawing.
        out[:SKIN] = child(out[:SKIN], faces, lm)
        for turn in range(2):
            even = out.copy()
            even[:SKIN] = fair(out[:SKIN], faces, lm)
            face.mirror_skin(even)
            again = dict(fine, steps=8, controls=120, rest=30)
            skin, cameras = bend(even[:SKIN], surface, views, cameras, again)
            free = smooth(-97, -91, first[:SKIN, 1])
            bent = even.copy()
            bent[:SKIN] = even[:SKIN] + free[:, None] * (skin - even[:SKIN])
            face.mirror_skin(bent)
            out = refine.seat_eyes(even, bent, refine.GLOBES, pupils, cameras[0], face)
        last = out.copy()
        last[:SKIN] = fair(out[:SKIN], faces, lm)
        face.mirror_skin(last)
        out = refine.seat_eyes(out, last, refine.GLOBES, pupils, cameras[0], face)
        out[:SKIN] = details(out[:SKIN], faces, lm)
        face.mirror_skin(out)
    size = np.linalg.norm(out[:SKIN] - first[:SKIN], axis=1)
    print(
        "Moved from the present head: largest",
        size.max().round(1),
        "mean on the face",
        size[:9409].mean().round(1),
        flush=True,
    )

    # Lids and lips go on their own lines last.
    traced = soft.lines(config, faces, out, lm)
    final = soft.fit(out, traced, config, cameras, face)
    if not args.present:
        final = corners(dome(final), faces, config, cameras)
        final = ears(final, faces, lm, config, cameras)
        final[:SKIN] = seal(final[:SKIN], lm)
    below = first[:SKIN, 1] < -97
    final[:SKIN][below] = first[:SKIN][below]
    # Her present neck is not quite the same on both sides. At the seam and
    # below it the skin is hers as it is, so the body still meets it.
    raw = source["base"].astype(float)[:SKIN]
    uneven = raw - first[:SKIN]
    print(
        "Her present neck is uneven by up to",
        np.abs(uneven[below]).max().round(2),
        "mm below the seam",
        flush=True,
    )
    lips = np.array(lm)[[62, 66]]
    final[14062:21451] += (final[lips] - first[lips]).mean(0)
    soft.carry(first, final)
    face.mirror_skin(final)
    final[:SKIN] += smooth(-80, -97, first[:SKIN, 1])[:, None] * uneven
    if not args.present:
        final = tuck(sockets(final), faces)
    centre = [refine.ball(final[a:b])[0] for a, b in refine.GLOBES]
    q = final[lm]
    shape = {
        "Pupils apart": round(float(centre[0][0] - centre[1][0]), 1),
        "Inner corners apart": round(float(q[42, 0] - q[39, 0]), 1),
        "Nose wings apart": round(float(q[69, 0] - q[68, 0]), 1),
        "Nose tip in front of its base": round(float(q[30, 2] - q[33, 2]), 1),
        "Nose tip in front of the inner corners": round(
            float(q[30, 2] - q[[39, 42], 2].mean()), 1
        ),
        "Bridge in front of the inner corners": round(
            float(q[27, 2] - q[[39, 42], 2].mean()), 1
        ),
        "Lips in front of the mouth corners": round(
            float(q[62, 2] - q[[48, 54], 2].mean()), 1
        ),
        "Upper lip in front of the chin": round(float(q[51, 2] - q[8, 2]), 1),
        "Outer corner behind the front of the eye": round(
            float(
                centre[0][2]
                + refine.ball(final[refine.GLOBES[0][0] : refine.GLOBES[0][1]])[1]
                - q[45, 2]
            ),
            1,
        ),
        "Eyes to chin": round(float(centre[0][1] - q[8, 1]), 1),
        "Eyes to crown": round(float(final[:SKIN, 1].max() - centre[0][1]), 1),
        "Nose base to chin": round(float(q[33, 1] - q[8, 1]), 1),
        "Ear, top to lobe": round(float(q[74, 1] - q[76, 1]), 1),
        "Ear tops apart": round(float(q[74, 0] - q[73, 0]), 1),
    }
    print("Shape", shape, flush=True)
    every = []
    for i, view in enumerate(views):
        for trace, _, *own in view["arcs"]:
            sheet, inside = own or (surface, view["inside"])
            m = outline.match(
                sheet, final[:SKIN], cameras[i], face, trace, inside=inside
            )
            every.append(m["distance"] / cameras[i][3])
    every = np.concatenate(every)
    print(
        "All outlines: rms",
        np.sqrt((every**2).mean()).round(3),
        "mean",
        abs(every).mean().round(3),
        "over 2 mm",
        int((abs(every) > 2).sum()),
        "of",
        len(every),
        flush=True,
    )
    line = hairline(final, faces, config, cameras, lm)
    table = {
        "cameras": cameras.round(3).tolist(),
        "shares": shares(final, lm, faces, cameras[0]),
        "spans_mm": spans(final, lm),
        "shape_mm": shape,
        "outlines_mm": report(final, config, views, cameras, surface),
        "soft_mm": soft.report(final, traced, cameras, face),
        "marks_mm": marks_report(final, config, lm, cameras),
    }
    print("Shares", table["shares"], flush=True)
    print("Spans", table["spans_mm"], flush=True)
    print("Cameras", cameras.round(2).tolist(), flush=True)
    low = first[:SKIN, 1] < -97
    print(
        "Neck below the seam moved", abs(final[:SKIN][low] - raw[low]).max(), flush=True
    )
    pairs = face.mirror_pairs()
    above = first[:SKIN, 1] > -80
    print(
        "Asymmetry above the neck",
        abs(final[:SKIN] - final[:SKIN][pairs] * [-1, 1, 1])[above].max().round(4),
        flush=True,
    )
    (run / "registration.json").write_text(json.dumps(table, indent=1) + "\n")
    np.savez(
        run / "fit.npz",
        old=source["base"],
        sym=first,
        new=final,
        cameras=cameras,
        hairline=line,
        brows=brows(final, faces, config, cameras[0], lm),
    )


main()
