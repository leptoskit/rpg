"""The skeleton every character shares.

Names and axes are those of Quaternius's Universal Animation Library, so its
clips play on our people without retargeting: a clip stores each bone's own
rotation, and those mean the same thing here because our axes are the same.
Bone lengths are the character's own. Only the pelvis moves, scaled by leg.

For every limb bone +Y runs along it, and turning about +X bends it the way a
body bends: elbows and fingers close, knees fold, the jaw drops, the eyes look
down, the wrap swings out. Metres, Y up, +Z to the front, his left is +X.

Quaternions are (x, y, z, w), as in glTF.
"""

import numpy as np

import human
from kit import smoothstep

# Each bone's axes in the T-pose of the Quaternius library. The right side is
# the mirror of the left. Quaternius's leaf bones carry no skin and are left out.
AXES = {
    "root": (-0.7071, 0.0, 0.0, 0.7071),
    "pelvis": (0.1258, 0.0, 0.0, 0.9921),
    "spine_01": (0.0614, 0.0, 0.0, 0.9981),
    "spine_02": (-0.0159, 0.0, 0.0, 0.9999),
    "spine_03": (-0.0162, 0.0, 0.0, 0.9999),
    "neck_01": (0.0949, 0.0, 0.0, 0.9955),
    "Head": (0.0163, 0.0, 0.0, 0.9999),
    "clavicle": (0.6140, 0.3508, 0.3511, -0.6137),
    "upperarm": (0.0060, -0.0061, 0.7071, -0.7071),
    "lowerarm": (-0.0061, 0.0061, 0.7071, -0.7071),
    "hand": (0.0, 0.0, 0.7071, -0.7071),
    "thumb": (0.8437, 0.4938, 0.1060, 0.1818),
    "index": (0.5, 0.5, -0.5, 0.5),
    "middle": (0.4884, 0.5113, -0.5113, 0.4883),
    "ring": (0.4909, 0.5090, -0.5090, 0.4909),
    "pinky": (0.4828, 0.5167, -0.5167, 0.4828),
    "thigh": (1.0, 0.0, 0.0, -0.0035),
    "calf": (0.9992, 0.0, 0.0, -0.0401),
    "foot": (0.8691, 0.0, 0.0, 0.4946),
    "ball": (0.0, 0.7071, 0.7071, 0.0),
}

FINGERS = ("thumb", "index", "middle", "ring", "pinky")
CLOTH = ("f", "fl", "l", "bl", "b", "br", "r", "fr")  # round the wrap from the front, to his left


def _bones():
    yield "root", None
    yield "pelvis", "root"
    for child, parent in (("spine_01", "pelvis"), ("spine_02", "spine_01"), ("spine_03", "spine_02"),
                          ("neck_01", "spine_03"), ("Head", "neck_01"), ("jaw", "Head"), ("eye_l", "Head"), ("eye_r", "Head")):
        yield child, parent
    for s in "lr":
        yield f"clavicle_{s}", "spine_03"
        yield f"upperarm_{s}", f"clavicle_{s}"
        yield f"lowerarm_{s}", f"upperarm_{s}"
        yield f"hand_{s}", f"lowerarm_{s}"
        for finger in FINGERS:
            yield f"{finger}_01_{s}", f"hand_{s}"
            yield f"{finger}_02_{s}", f"{finger}_01_{s}"
            yield f"{finger}_03_{s}", f"{finger}_02_{s}"
    for s in "lr":
        yield f"thigh_{s}", "pelvis"
        yield f"calf_{s}", f"thigh_{s}"
        yield f"foot_{s}", f"calf_{s}"
        yield f"ball_{s}", f"foot_{s}"
    # Side panels ride on the thighs, so a clip with no cloth tracks still
    # keeps the legs covered.
    for name in CLOTH:
        yield f"cloth_{name}_01", {"l": "thigh_l", "r": "thigh_r"}.get(name[-1], "pelvis")
        yield f"cloth_{name}_02", f"cloth_{name}_01"


PARENT = dict(_bones())
NAMES = list(PARENT)
INDEX = {name: i for i, name in enumerate(NAMES)}
PARENTS = np.array([-1 if PARENT[n] is None else INDEX[PARENT[n]] for n in NAMES])


# --- Rotations -----------------------------------------------------------


def matrix(q):
    """Rotation matrices (..., 3, 3) from quaternions (..., 4)."""
    q = np.asarray(q, dtype=float)
    q = q / np.linalg.norm(q, axis=-1, keepdims=True)
    x, y, z, w = np.moveaxis(q, -1, 0)
    return np.stack([
        np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
        np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
        np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1),
    ], -2)


def quaternion(m):
    """Quaternions from rotation matrices, by the largest component."""
    m = np.asarray(m, dtype=float)
    d = np.stack([m[..., 0, 0], m[..., 1, 1], m[..., 2, 2]], -1)
    trace = d.sum(-1)
    q = np.stack([1 + 2 * d[..., 0] - trace, 1 + 2 * d[..., 1] - trace, 1 + 2 * d[..., 2] - trace, 1 + trace], -1)
    best = q.argmax(-1)
    off = lambda i, j, sign: m[..., i, j] + sign * m[..., j, i]
    columns = [
        np.stack([q[..., 0], off(1, 0, 1), off(2, 0, 1), off(2, 1, -1)], -1),
        np.stack([off(1, 0, 1), q[..., 1], off(2, 1, 1), off(0, 2, -1)], -1),
        np.stack([off(2, 0, 1), off(2, 1, 1), q[..., 2], off(1, 0, -1)], -1),
        np.stack([off(2, 1, -1), off(0, 2, -1), off(1, 0, -1), q[..., 3]], -1),
    ]
    out = np.take_along_axis(np.stack(columns, -2), best[..., None, None], -2)[..., 0, :]
    return out / np.linalg.norm(out, axis=-1, keepdims=True)


def multiply(a, b):
    ax, ay, az, aw = np.moveaxis(np.asarray(a, dtype=float), -1, 0)
    bx, by, bz, bw = np.moveaxis(np.asarray(b, dtype=float), -1, 0)
    return np.stack([
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    ], -1)


def turn(axis, degrees):
    """A quaternion (or one per angle) turning about `axis`."""
    half = np.radians(np.asarray(degrees, dtype=float)) / 2
    axis = np.asarray(axis, dtype=float)
    axis = axis / np.linalg.norm(axis, axis=-1, keepdims=True)
    return np.concatenate([axis * np.sin(half)[..., None], np.cos(half)[..., None]], -1)


def between(a, b):
    """The smallest rotation, as a matrix, that takes direction a to b."""
    a, b = unit(a), unit(b)
    v, c = np.cross(a, b), a @ b
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def axes(name):
    """A bone's T-pose axes as a matrix. The right side mirrors the left."""
    stem, _, side = name.rpartition("_") if name[-2:] in ("_l", "_r") else (name, "", "")
    key = stem if stem in AXES else stem.rpartition("_")[0]
    m = matrix(AXES[key])
    if side == "r":
        m = np.diag([-1, 1, 1]) @ m @ np.diag([-1, 1, 1])
    return m


# --- Fitting it to a body ------------------------------------------------

_CUBES = {
    "root": "ground", "pelvis": "pelvis", "spine_01": "spine-4", "spine_02": "spine-3", "spine_03": "spine-2",
    "neck_01": "neck", "Head": "head",
    "clavicle": "clavicle", "upperarm": "shoulder", "lowerarm": "elbow", "hand": "hand",
    "thigh": "upper-leg", "calf": "knee", "foot": "ankle", "ball": "foot-1",
}


def joints(base, points):
    """Where each bone starts on a body, from the base mesh's joint markers."""
    def cube(name):
        return points[base.vertices["joint-" + name]].mean(0)

    at = {}
    for name in NAMES:
        stem, side = (name[:-2], name[-1]) if name[-2:] in ("_l", "_r") else (name, "")
        if name in _CUBES:
            at[name] = cube(_CUBES[name])
        elif stem in _CUBES:
            at[name] = cube(f"{side}-{_CUBES[stem]}")
        elif stem[:-3] in FINGERS:
            at[name] = cube(f"{side}-finger-{FINGERS.index(stem[:-3]) + 1}-{int(stem[-2:])}")
        elif stem == "eye":
            eye = points[base.vertices[f"helper-{side}-eye"]]
            at[name] = (eye.max(0) + eye.min(0)) / 2
    # The jaw turns just in front of the ears.
    canon = base.positions[: human.BODY_VERTICES] * 10
    hinge = np.linalg.norm(np.abs(canon) - (6.4, 70.2, 6.8), axis=1) < 1.2
    at["jaw"] = points[: human.BODY_VERTICES][hinge].mean(0) * (0, 1, 1)
    at["root"] = np.zeros(3)
    tips = {f"{f}_{s}": cube(f"{s}-finger-{i + 1}-4") for i, f in enumerate(FINGERS) for s in "lr"}
    tips["chin"] = points[747]
    return at, tips


class Skeleton:
    """Rest pose of one character: joint positions and bone axes in the world."""

    def __init__(self, at, tips):
        self.position = np.zeros((len(NAMES), 3))
        self.rotation = np.tile(np.eye(3), (len(NAMES), 1, 1))
        for name in NAMES:
            if name in at:
                self.position[INDEX[name]] = at[name]
        frame = {name: axes(name) for name in ("root", "pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "Head")}
        for s in "lr":
            frame[f"clavicle_{s}"] = axes(f"clavicle_{s}")
            shoulder, elbow, wrist = (at[f"{b}_{s}"] for b in ("upperarm", "lowerarm", "hand"))
            upper, lower = unit(elbow - shoulder), unit(wrist - elbow)
            hinge = unit(np.cross(upper, lower))
            frame[f"upperarm_{s}"] = np.stack([hinge, upper, np.cross(hinge, upper)], 1)
            frame[f"lowerarm_{s}"] = np.stack([hinge, lower, np.cross(hinge, lower)], 1)
            along = unit(at[f"middle_01_{s}"] - wrist)
            thumbward = at[f"index_01_{s}"] - at[f"pinky_01_{s}"]
            thumbward = unit(thumbward - along * (thumbward @ along))
            hand = np.stack([np.cross(along, thumbward), along, thumbward], 1)
            frame[f"hand_{s}"] = hand
            to_library = hand @ axes(f"hand_{s}").T
            for finger in FINGERS:
                chain = [at[f"{finger}_0{k}_{s}"] for k in (1, 2, 3)] + [tips[f"{finger}_{s}"]]
                for k in (1, 2, 3):
                    m = to_library @ axes(f"{finger}_0{k}_{s}")
                    frame[f"{finger}_0{k}_{s}"] = between(m[:, 1], chain[k] - chain[k - 1]) @ m
            hip, knee, ankle, ball = (at[f"{b}_{s}"] for b in ("thigh", "calf", "foot", "ball"))
            for bone, direction in (("thigh", knee - hip), ("calf", ankle - knee)):
                m = axes(f"{bone}_{s}")
                frame[f"{bone}_{s}"] = between(m[:, 1], direction) @ m
            toe_out = np.arctan2(ball[0] - ankle[0], ball[2] - ankle[2])
            spin = matrix(turn((0, 1, 0), np.degrees(toe_out)))
            for bone in ("foot", "ball"):
                frame[f"{bone}_{s}"] = spin @ axes(f"{bone}_{s}")
        chin = unit(tips["chin"] - at["jaw"])
        frame["jaw"] = np.stack([[1, 0, 0], chin, np.cross([1, 0, 0], chin)], 1)
        frame["eye_l"] = frame["eye_r"] = np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])
        for name, m in frame.items():
            self.rotation[INDEX[name]] = m
        self.drop = 0.0
        self.soles = {}

    def stand_on(self, points, weights):
        """Remembers the points under each foot, in the space of the bone that moves them."""
        for s in "lr":
            self.soles[s] = {}
            for bone in (f"foot_{s}", f"ball_{s}"):
                i = INDEX[bone]
                under = points[(weights[:, i] > 0.6) & (points[:, 1] < 0.012)]
                self.soles[s][bone] = (under - self.position[i]) @ self.rotation[i]

    def wrap(self, center, waist, reach, long):
        """Places the cloth bones round the waist, two to a strip, hanging straight down."""
        self.drop = long  # from the waist to the hem
        for k, name in enumerate(CLOTH):
            angle = 2 * np.pi * k / len(CLOTH)
            out = np.array([np.sin(angle), 0, np.cos(angle)])
            down = np.array([0.0, -1.0, 0.0])
            for part, share in (("01", 0.0), ("02", 0.5)):
                i = INDEX[f"cloth_{name}_{part}"]
                self.position[i] = np.array([center[0], waist, center[1]]) + out * reach[k] + down * long * share
                self.rotation[i] = np.stack([np.cross(down, out), down, out], 1)

    def local(self):
        """Rest rotation and translation of each bone inside its parent."""
        rotation, translation = self.rotation.copy(), self.position.copy()
        for i, p in enumerate(PARENTS):
            if p >= 0:
                rotation[i] = self.rotation[p].T @ self.rotation[i]
                translation[i] = self.rotation[p].T @ (self.position[i] - self.position[p])
        return quaternion(rotation), translation

    def pose(self, local, moved=()):
        """World rotations and positions for local quaternions (frames, bones, 4).

        `moved` gives a few bones, by name, a translation of their own.
        """
        local = np.asarray(local, dtype=float)
        frames = local.shape[0]
        _, offset = self.local()
        inside = matrix(local)
        rotation = np.empty((frames, len(NAMES), 3, 3))
        position = np.empty((frames, len(NAMES), 3))
        for i, p in enumerate(PARENTS):
            step = moved[NAMES[i]] if NAMES[i] in moved else np.broadcast_to(offset[i], (frames, 3))
            if p < 0:
                rotation[:, i], position[:, i] = inside[:, i], step
            else:
                rotation[:, i] = rotation[:, p] @ inside[:, i]
                position[:, i] = position[:, p] + np.einsum("fij,fj->fi", rotation[:, p], step)
        return rotation, position

    def skin(self, points, joints4, weights4, rotation, position):
        """Moves rest `points` with a pose: linear blend skinning, (frames, N, 3)."""
        turn_ = np.einsum("fbij,bkj->fbik", rotation, self.rotation)
        move = position - np.einsum("fbij,bj->fbi", turn_, self.position)
        moved = np.zeros((len(rotation), len(points), 3))
        for k in range(joints4.shape[1]):
            j = joints4[:, k]
            moved += weights4[None, :, k, None] * (np.einsum("fnij,nj->fni", turn_[:, j], points) + move[:, j])
        return moved


# --- Skin weights --------------------------------------------------------


def dense_weights(base):
    """The base mesh's CC0 weights as (vertices, bones), before the jaw."""
    weights = np.zeros((len(base.positions), len(NAMES)))
    for bone, (vertices, amounts) in base.weights().items():
        name = {"Root": "root", "head": "Head"}.get(bone, bone)
        weights[vertices, INDEX[name]] = amounts
    # A wrist gives over a few centimetres. The source gives it hardly one, and it folds when the hand turns.
    canon = base.positions * 10
    for s in "lr":
        elbow, wrist = (canon[base.vertices[f"joint-{s}-{j}"]].mean(0) for j in ("elbow", "hand"))
        lower, hand = INDEX[f"lowerarm_{s}"], INDEX[f"hand_{s}"]
        both = weights[:, lower] + weights[:, hand]
        share = smoothstep(-3.6, 2.0, (canon - wrist) @ unit(wrist - elbow))
        weights[:, lower], weights[:, hand] = both * (1 - share), both * share
    total = weights.sum(1, keepdims=True)
    weights[total[:, 0] < 1e-6, INDEX["Head"]] = 1
    return weights / np.maximum(weights.sum(1, keepdims=True), 1e-9)


def four(weights):
    """The four strongest bones of each vertex, summing to one."""
    order = np.argsort(-weights, axis=1)[:, :4]
    amounts = np.take_along_axis(weights, order, 1)
    amounts[amounts < 0.01] = 0
    amounts /= amounts.sum(1, keepdims=True)
    order[amounts == 0] = 0
    return order, amounts


def stand(points, weights, at, degrees):
    """Brings splayed legs under the hips, keeping the soles flat."""
    moved = points.copy()
    at = {k: v.copy() for k, v in at.items()}
    legs = {}
    for s, sign in (("l", -1), ("r", 1)):
        swing = matrix(turn((0, 0, 1), sign * degrees))
        hip = at[f"thigh_{s}"].copy()
        for bone in ("thigh", "calf"):
            legs[INDEX[f"{bone}_{s}"]] = (swing, hip - swing @ hip)
        ankle = at[f"foot_{s}"]
        shift = swing @ (ankle - hip) + hip - ankle
        for bone in ("foot", "ball"):
            legs[INDEX[f"{bone}_{s}"]] = (np.eye(3), shift)
    delta = np.zeros_like(points)
    for i, (r, t) in legs.items():
        delta += weights[:, i, None] * (points @ r.T + t - points)
    return moved + delta
