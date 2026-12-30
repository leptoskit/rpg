"""Bend a fitted head on to traced outlines, the same amount on both sides.

The identity fit gives a plausible face near the drawing. This adds one smooth
displacement field to it. The unknowns are the displacements of a few hundred
points on one half of the skin. A thin-plate energy keeps the field smooth, so
the lids, lips and nostrils of the scan ride along and keep their shape.

Outlines pull across themselves only. Marks pull in both image directions.
Depth costs more than a sideways move, because only the turned views see it.
"""

import numpy as np
import outline


def mirrored(p):
    return p * [-1, 1, 1]


def spread(points, count, seeds):
    """Farthest point sampling, starting from the given rows."""
    chosen = list(seeds)
    d = np.min(np.linalg.norm(points[:, None] - points[chosen], axis=2), axis=1)
    while len(chosen) < count:
        i = int(d.argmax())
        chosen.append(i)
        d = np.minimum(d, np.linalg.norm(points - points[i], axis=1))
    return np.array(chosen)


def plate(controls):
    """Inverse of the thin-plate system. Its first rows are the bending energy."""
    n = len(controls)
    tail = np.c_[np.ones(n), controls]
    kernel = -np.linalg.norm(controls[:, None] - controls, axis=2)
    return np.linalg.inv(np.block([[kernel, tail], [tail.T, np.zeros((4, 4))]]))[:, :n]


def spline(controls, inverse, points):
    """Rows that turn values at the controls into values at any point."""
    r = -np.linalg.norm(points[:, None] - controls, axis=2)
    return np.c_[r, np.ones(len(points)), points] @ inverse


class Field:
    """Displacements at half the controls, extended smoothly to any point."""

    def __init__(self, half):
        # Points within a millimetre of the middle have no partner.
        self.middle = np.abs(half[:, 0]) < 1.0
        half = half.copy()
        half[self.middle, 0] = 0
        self.half = half
        self.pair = np.flatnonzero(~self.middle)
        self.full = np.vstack((half, mirrored(half[self.pair])))
        self.inverse = plate(self.full)
        # Energy of the bend for unit displacements of the controls.
        self.energy = self.inverse[: len(self.full)]

    def weights(self, points):
        """Rows that turn control displacements into displacements here."""
        w = spline(self.full, self.inverse, points)
        n = len(self.half)
        same, other = w[:, :n], np.zeros((len(points), n))
        other[:, self.pair] = w[:, n:]
        # Sideways the far side moves the opposite way.
        return np.stack((same - other, same + other, same + other), axis=1)

    def smoothness(self):
        n = len(self.half)
        root = []
        fold = np.zeros((len(self.full), n))
        fold[np.arange(n), np.arange(n)] = 1
        for sign in (-1, 1, 1):
            f = fold.copy()
            f[np.arange(n, len(self.full)), self.pair] = sign
            e = f.T @ self.energy @ f
            value, vector = np.linalg.eigh((e + e.T) / 2)
            root.append((vector * np.sqrt(np.maximum(value, 0))).T)
        return root


def lens(points, camera, face):
    """Pixels, and their change per millimetre of movement."""
    axes = face.rotation(*camera[:3])
    image = face.project(points, camera)
    depth = 1 - (points @ axes[2]) / face.DISTANCE
    j = (
        np.array([camera[3], -camera[3]])[None, :, None] * axes[None, :2]
        + (image - camera[4:])[:, :, None] * axes[2] / face.DISTANCE
    ) / depth[:, None, None]
    return image, j


def observe(basis, points, camera, face, column, total):
    """Pixels of these points, and the Jacobian for every unknown."""
    image, j = lens(points, camera, face)
    full = np.zeros((len(points), 2, total))
    full[:, :, : basis.shape[2]] = np.einsum("nak,nkc->nac", j, basis)
    full[:, :, column : column + 6] = np.stack(
        [(face.project(points, camera + e) - image) / 1e-5 for e in 1e-5 * np.eye(6)],
        axis=2,
    )
    return image, full


def loop(faces, first, second):
    """Vertices of the edge loop that starts first, second. Closed loops only."""
    near, used = {}, {}
    for t, q in enumerate(faces):
        for i, a in enumerate(q):
            near.setdefault(a, set()).update((q[i - 1], q[(i + 1) % len(q)]))
            used.setdefault(a, set()).add(t)
    out = [first, second]
    while True:
        a, b = out[-2:]
        beside = {v for t in used[a] & used[b] for v in faces[t]}
        ahead = near[b] - beside
        if len(near[b]) != 4 or len(ahead) != 1:
            raise ValueError(f"The loop from {first} breaks at vertex {b}")
        step = ahead.pop()
        if step == first:
            return np.array(out)
        out.append(step)


def nearest(points, trace):
    """Closest point on a polyline, and the normal of the segment it lies on."""
    a, b = trace[:-1], trace[1:]
    along = b - a
    t = np.einsum("nsk,sk->ns", points[:, None] - a, along) / (along**2).sum(1)
    q = a + np.clip(t, 0, 1)[:, :, None] * along
    best = np.linalg.norm(points[:, None] - q, axis=2).argmin(1)
    normal = np.column_stack((along[:, 1], -along[:, 0]))[best]
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    return q[np.arange(len(points)), best], normal


def solve(base, basis, prior, surface, views, cameras, face, options):
    """Damped Gauss-Newton on any linear basis of the skin.

    ``basis`` is (vertices, 3, unknowns). ``prior`` is a pair (rows, values)
    that the unknowns should satisfy. ``views`` holds, for each camera, a dict
    with ``inside``, ``arcs`` as rows of (trace, weight) and ``marks`` as rows
    of (vertex, x, y, weight). An arc may add its own surface and inside point. Optional ``loops`` are rows of (vertices, trace,
    weight): each vertex may slide along its trace but not leave it. Weights
    are per millimetre at the eye plane.
    """
    count = basis.shape[2]
    total = count + 6 * len(views)
    x = np.zeros(count)
    first, cameras = np.array(cameras, float), np.array(cameras, float)
    stiff = np.array(options["camera"], float)
    moved = base
    for step in range(options["steps"]):
        left, right = [np.pad(prior[0], ((0, 0), (0, total - count)))], []
        right.append(prior[1] - prior[0] @ x)
        # Early on the outline may be far away, or missing under a soft jaw.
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
                _, full = observe(
                    (basis[a] + basis[b]) / 2,
                    (moved[a] + moved[b]) / 2,
                    cam,
                    face,
                    column,
                    total,
                )
                d = m["distance"]
                # A few stray matches must not drag the surface.
                w = weight / cam[3]
                w /= np.sqrt(1 + (d / cam[3] / options["tolerance"]) ** 2)
                left.append(np.einsum("na,nab->nb", m["normal"], full) * w[:, None])
                right.append(-d * w)
            for v, trace, weight in view.get("loops", ()):
                image, full = observe(basis[v], moved[v], cam, face, column, total)
                q, normal = nearest(image, trace)
                w = weight / cam[3]
                left.append(np.einsum("na,nab->nb", normal, full) * w)
                right.append(((q - image) * normal).sum(1) * w)
            marks = np.array(view["marks"], float)
            v = marks[:, 0].astype(int)
            image, full = observe(basis[v], moved[v], cam, face, column, total)
            w = marks[:, 3:] / cam[3]
            left.append((full * w[:, :, None]).reshape(-1, total))
            right.append(((marks[:, 1:3] - image) * w).ravel())
            block = np.zeros((6, total))
            block[:, column : column + 6] = np.diag(stiff)
            left.append(block)
            right.append(stiff * (first[i] - cam))
        a, b = np.vstack(left), np.concatenate(right)
        change = np.linalg.solve(a.T @ a + 1e-6 * np.eye(total), a.T @ b)
        x += 0.8 * change[:count]
        cameras += 0.8 * change[count:].reshape(-1, 6)
        moved = base + basis @ x
    return x, moved, cameras


def bend(base, surface, views, cameras, face, options):
    """Add the smooth field. The back of the skull and the neck stay put."""
    marked = {int(m[0]) for v in views for m in v["marks"]}
    marked |= {int(i) for v in views for row in v.get("loops", ()) for i in row[0]}
    marked = sorted(marked)
    near = base[marked] * (
        np.where(base[marked, :1] < 0, -1, 1) * [1, 0, 0] + [0, 1, 1]
    )
    pool = np.vstack((near, base[: options["pool_end"]]))
    pool = pool[pool[:, 0] >= -0.01]
    field = Field(pool[spread(pool, options["controls"], [0])])
    n = len(field.half)
    hold = options["hold"] + options["anchor"] * np.clip(
        (options["free_depth"] - field.half[:, 2]) / 30, 0, 1
    )
    rows = np.zeros((6 * n, 3 * n))
    for k, energy in enumerate(field.smoothness()):
        at = slice(k * n, (k + 1) * n)
        rows[at, at] = energy * options["bend"]
        stay = hold + (options["depth"] if k == 2 else 0)
        if k == 0:
            stay = np.where(field.middle, 100, stay)
        rows[(3 + k) * n : (4 + k) * n, at] = np.diag(stay)
    weights = field.weights(base)
    basis = np.zeros((len(base), 3, 3 * n))
    for k in range(3):
        basis[:, k, k * n : (k + 1) * n] = weights[:, k]
    prior = rows, np.zeros(len(rows))
    return solve(base, basis, prior, surface, views, cameras, face, options)[1:]


def ball(points):
    """Least-squares sphere through a globe."""
    rows = np.c_[2 * points, np.ones(len(points))]
    c = np.linalg.lstsq(rows, (points**2).sum(1), rcond=None)[0]
    return c[:3], np.sqrt(c[3] + c[:3] @ c[:3])


def seat_eyes(
    before, after, globes, pupils, camera, face, *, inset=0, touch=1.6, fade=9.0
):
    """Turn the drawn pupils into globe positions and wrap the lids round them.

    ``before`` is a head whose lids fit its globes, ``after`` the same skin once
    moved, still with the old globes. Each globe moves as a rigid unit. A lid
    keeps the distance it had from the surface of the globe, so it can neither
    sink into the eye nor float in front of it. ``inset`` then sets the globe
    back by that many millimetres, for a scan whose lid margin cuts into it.
    """
    from sculpt import smooth

    out = after.copy()
    skin = slice(0, 11248)
    axes = face.rotation(*camera[:3])
    spots = []
    for (start, stop), pupil in zip(globes, pupils, strict=True):
        old, radius = ball(before[start:stop])
        d = np.linalg.norm(before[skin] - old, axis=1)
        ring = np.flatnonzero((d < radius + touch) & (before[skin, 2] > old[2]))
        depth = old[2] + np.mean(after[ring, 2] - before[ring, 2])
        # Walk down the ray through the pupil to that depth. The pupil sits on
        # the front of the globe, which looks straight ahead in the drawing.
        ray = np.array(
            [
                (pupil[0] - camera[4]) / camera[3],
                -(pupil[1] - camera[5]) / camera[3],
                0,
            ]
        )
        eye = np.array([0, 0, face.DISTANCE]) @ axes
        toward = ray @ axes - eye
        front = eye + toward * ((depth + radius - eye[2]) / toward[2])
        spots.append(np.array([*front[:2], depth]))
    # One face: average the two sides, then mirror.
    left, right = spots
    mean = (left + right * [-1, 1, 1]) / 2
    for (start, stop), spot in zip(globes, (mean, mean * [-1, 1, 1]), strict=True):
        old, radius = ball(before[start:stop])
        out[start:stop] = before[start:stop] + spot - old - [0, 0, inset]
        was = np.linalg.norm(before[skin] - old, axis=1)
        way = after[skin] - spot
        now = np.linalg.norm(way, axis=1)
        near = smooth(fade, touch, was - radius) * smooth(
            old[2] - 7, old[2] + 1, before[skin, 2]
        )
        out[skin] += way * (near * (was / np.maximum(now, 1e-6) - 1))[:, None]
    return out


GLOBES = ((21451, 22221), (23021, 23791))
# Per kind of mark. The jaw marks are left out: the outlines replace them.
MARKS = (
    (range(17, 27), 0.3),
    (range(27, 36), 0.7),
    (range(36, 48), 1.1),
    (range(48, 68), 0.9),
    ((48, 54), 2.0),
    (range(68, 70), 2.5),
    (range(70, 79), 0.5),
)
CAMERA = (1.0, 1.0, 1.5, 20, 0.15, 0.15)


def drawing(target, config, landmarks, faces):
    """The three views of a turnaround as arcs and weighted marks."""
    weight = {k: w for keys, w in MARKS for k in keys}
    out = []
    for name, marks in (
        ("front", target.FRONT),
        ("three", target.THREE),
        ("side", target.PROFILE),
    ):
        x, y, w, h = target.VIEWS[name]
        # An invented profile never agrees with the other two in every feature.
        trust = 0.45 if name == "side" else 1
        rows = [
            (landmarks[k], *xy, weight[k] * trust)
            for k, xy in marks.items()
            if k in weight
        ]
        loops = []
        for start, trace in config["lids"].get(name, {}).values():
            closed = np.array([*trace, trace[0]], float)
            loops.append((loop(faces[:11144], *start), closed, 1.6))
        out.append(
            {
                "inside": (x + w * 0.61, y + h * 0.61),
                "arcs": [(np.array(a, float), 1.0) for a in config[name].values()],
                "marks": rows,
                "loops": loops,
            }
        )
    return out


def skin_surface(faces, end=9409):
    allowed = np.zeros(11248, bool)
    allowed[:end] = True
    return outline.Surface(faces[:11144], allowed)


def identity(base, modes, start, views, cameras, faces, face, penalty):
    """Choose the coefficients again, now that whole outlines have a say.

    The penalty pulls towards the average face, not towards the first guess.
    """
    basis = modes[:, :11248].transpose(1, 2, 0)
    skin = base[:11248] + basis @ start
    prior = penalty * np.eye(len(start)), -penalty * start
    options = {"steps": 10, "camera": CAMERA, "tolerance": 3.0}
    x, _, cameras = solve(
        skin, basis, prior, skin_surface(faces), views, cameras, face, options
    )
    total = start + x
    print(
        "Identity from outlines: largest",
        abs(total).max().round(2),
        "norm",
        np.linalg.norm(total).round(2),
        flush=True,
    )
    if abs(total).max() > 2.6:
        raise ValueError("Outlines ask for an implausible identity")
    return total, cameras


def follow(head, config, views, cameras, faces, face, *, again=False):
    """Seat the eyes, bend what is left on to the outlines, seat them again.

    Run it once more with ``again`` after sculpting, so that a deeper cheek or
    a sharper jaw cannot push the face off its outlines.
    """
    pupils = config["pupils"]
    if not again:
        head = seat_eyes(head, head, GLOBES, pupils, cameras[0], face)
    options = {
        "steps": 12,
        "camera": [1.5, 1.5, 2, 30, 0.3, 0.3],
        "tolerance": 3.0,
        "controls": config["controls"],
        "pool_end": 9409,
        "hold": 0.03,
        "anchor": 1.5,
        "free_depth": -95,
        "depth": 0.08,
        "bend": config["bend"],
    }
    skin, cameras = bend(
        head[:11248], skin_surface(faces), views, cameras, face, options
    )
    size = np.linalg.norm(skin - head[:11248], axis=1)
    print(
        "Bend: largest",
        size.max().round(2),
        "mean on the face",
        size[:9409].mean().round(2),
        flush=True,
    )
    out = np.vstack((skin, head[11248:]))
    inset = 0 if again else config.get("inset", 0)
    out = seat_eyes(head, out, GLOBES, pupils, cameras[0], face, inset=inset)
    # Teeth, gums and tongue go where the lips went.
    lips = np.array(face.L)[[62, 66]]
    out[14062:21451] += (out[lips] - head[lips]).mean(0)
    return out, cameras


def report(head, config, cameras, faces, face, views):
    """Mean and worst distance from every traced outline, in millimetres."""
    surface = skin_surface(faces)
    rows = {}
    for i, (name, view) in enumerate(zip(("front", "three", "side"), views)):
        for arc, (trace, _) in zip(config[name], view["arcs"]):
            m = outline.match(
                surface, head[:11248], cameras[i], face, trace, inside=view["inside"]
            )
            d = m["distance"] / cameras[i][3]
            rows[f"{name} {arc}"] = [
                round(float(abs(d).mean()), 2),
                round(float(d[abs(d).argmax()]), 2),
                m["missed"],
            ]
            print(f"{name} {arc:10} mean {rows[f'{name} {arc}']}", flush=True)
    return rows
