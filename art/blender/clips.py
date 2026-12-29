"""Movement for the shared skeleton: borrowed clips, reshaped to fit a character.

A `Motion` starts from a CC0 clip or from a standing pose. It is then changed
in the world, one bone at a time, and its legs are solved again so the feet
stay where they are put. `person.py` writes the result into the GLB.

Metres, Y up, +Z ahead. Clips play on the spot; `speed` says how fast the
ground must pass for the feet not to slide.
"""

import numpy as np

import drape
import face
import glb
import skeleton
from skeleton import INDEX, NAMES, PARENTS, matrix, multiply, quaternion, turn, unit

RATE = 30  # keys a second
SIDES = "lr"


class Library:
    """The clips in one GLB made for the Quaternius or Mesh2Motion skeleton."""

    def __init__(self, *paths):
        self.clips = {}
        for path in paths:
            document, blob = glb.read(path)
            nodes = document["nodes"]
            for entry in document["animations"]:
                self.clips[entry["name"]] = (document, blob, nodes, entry)

    def sample(self, name, frames, start=0.0, end=None):
        """World rotations (frames, bones, 3, 3) on our axes, and the hip's path."""
        document, blob, nodes, entry = self.clips[name]
        parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
        tracks, last = {}, 0.0
        for channel in entry["channels"]:
            sampler = entry["samplers"][channel["sampler"]]
            times = glb.values(document, blob, sampler["input"])[:, 0]
            tracks[channel["target"]["node"], channel["target"]["path"]] = times, glb.values(document, blob, sampler["output"])
            last = max(last, times[-1])
        at = np.linspace(start, last if end is None else end, frames)

        def track(node, path, rest):
            if (node, path) not in tracks:
                return np.tile(np.asarray(rest, dtype=float), (frames, 1))
            times, values = tracks[node, path]
            if path == "rotation":
                values = values * np.concatenate([[1], np.cumprod(np.where((values[1:] * values[:-1]).sum(1) < 0, -1, 1))])[:, None]
            return np.stack([np.interp(at, times, values[:, k]) for k in range(values.shape[1])], 1)

        posed, rest = {}, {}

        def place(node):
            if node in posed:
                return
            entry_ = nodes[node]
            r0, t0 = entry_.get("rotation", (0, 0, 0, 1)), entry_.get("translation", (0, 0, 0))
            r, t = matrix(track(node, "rotation", r0)), track(node, "translation", t0)
            r_, t_ = matrix(r0), np.asarray(t0, dtype=float)
            if node in parent:
                place(parent[node])
                pr, pt = posed[parent[node]]
                r, t = pr @ r, pt + np.einsum("fij,fj->fi", pr, t)
                qr, qt = rest[parent[node]]
                r_, t_ = qr @ r_, qt + qr @ t_
            posed[node], rest[node] = (r, t), (r_, t_)

        number = {n.get("name"): i for i, n in enumerate(nodes)}
        out = np.zeros((frames, len(NAMES), 3, 3))
        for i, bone in enumerate(NAMES):
            node = number.get(bone, number.get(bone.lower()))
            if node is None:
                out[:, i] = np.nan
                continue
            place(node)
            # Any small difference in rest axes is taken out here.
            out[:, i] = posed[node][0] @ rest[node][0].T @ skeleton.axes(bone)
        pelvis = number["pelvis"]
        place(number["thigh_l"])
        return out, posed[pelvis][1], rest[number["thigh_l"]][1][1]


def hand(side, along, palm):
    """Axes of a hand whose fingers point `along` and whose palm faces `palm`."""
    along = unit(along)
    palm = np.asarray(palm, dtype=float)
    x = unit(palm - (palm @ along) * along) * (1 if side == "l" else -1)
    return np.stack([x, along, np.cross(x, along)], 1)


class Motion:
    """One clip in the making: every bone's own rotation, frame by frame."""

    def __init__(self, name, body, seconds, loop=True, rate=RATE):
        self.name, self.body, self.seconds, self.loop = name, body, seconds, loop
        self.frames = max(2, round(seconds * rate) + 1)
        self.phase = np.linspace(0, 1, self.frames)
        rest, offset = body.local()
        self.local = np.tile(rest, (self.frames, 1, 1))
        self.translations = {"pelvis": np.tile(offset[INDEX["pelvis"]], (self.frames, 1))}
        self.face = np.zeros((self.frames, len(face.SHAPES)))
        self.speed = 0.0

    # --- Starting points ---

    def borrow(self, library, clip, start=0.0, end=None, turns=1):
        """Takes a library clip, its hip path scaled to this character's legs."""
        rotation, hip, tall = library.sample(clip, self.frames, start, end)
        rest = self.body.rotation
        for i, p in enumerate(PARENTS):
            missing = np.isnan(rotation[:, i]).any()
            if missing:
                local = rest[p].T @ rest[i] if p >= 0 else rest[i]
                rotation[:, i] = (rotation[:, p] @ local) if p >= 0 else local
        self._from_world(rotation)
        scale = self.body.position[INDEX["thigh_l"], 1] / tall
        self.move_hips(hip * scale, absolute=True)
        return self

    def _from_world(self, rotation):
        for i, p in enumerate(PARENTS):
            inside = np.swapaxes(rotation[:, p], 1, 2) @ rotation[:, i] if p >= 0 else rotation[:, i]
            self.local[:, i] = quaternion(inside)

    # --- Reading and changing the pose, in the world ---

    def world(self):
        return self.body.pose(self.local, self.translations)

    def at(self, bone):
        return self.world()[1][:, INDEX[bone]]

    def move_hips(self, by, absolute=False):
        self.place("pelvis", by if absolute else self.at("pelvis") + by)

    def place(self, bone, at):
        """Moves a bone's own origin to a point in the world."""
        rotation, position = self.world()
        p = PARENTS[INDEX[bone]]
        self.translations[bone] = np.einsum("fji,fj->fi", rotation[:, p], at - position[:, p])

    def aim(self, bone, rotation, keep=()):
        """Gives a bone a world rotation. Bones in `keep` hold theirs; the rest follow."""
        before, _ = self.world()
        held = {name: before[:, INDEX[name]].copy() for name in keep}
        i, p = INDEX[bone], PARENTS[INDEX[bone]]
        self.local[:, i] = quaternion(np.swapaxes(before[:, p], 1, 2) @ rotation)
        for name in keep:
            now, _ = self.world()
            self.local[:, INDEX[name]] = quaternion(np.swapaxes(now[:, PARENTS[INDEX[name]]], 1, 2) @ held[name])

    def lean(self, bone, axis, degrees, keep=()):
        """Turns a bone, and all it carries, about a world axis."""
        q = matrix(turn(np.broadcast_to(np.asarray(axis, dtype=float), (self.frames, 3)), np.broadcast_to(degrees, self.frames)))
        self.aim(bone, q @ self.world()[0][:, INDEX[bone]], keep)

    def bend(self, bone, degrees, axis=(1, 0, 0)):
        """Turns a bone about its own axis: +X closes a joint."""
        q = turn(np.broadcast_to(np.asarray(axis, dtype=float), (self.frames, 3)), np.broadcast_to(degrees, self.frames))
        self.local[:, INDEX[bone]] = multiply(self.local[:, INDEX[bone]], q)

    def reach(self, upper, lower, end, goal, pole=None, hold=None):
        """Solves a two-bone limb so `end` arrives at `goal`, bending towards `pole`."""
        rotation, position = self.world()
        a, b, c = (position[:, INDEX[n]] for n in (upper, lower, end))
        one, two = np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1)
        to = goal - a
        far = np.linalg.norm(to, axis=1)
        far_ = np.clip(far, np.abs(one - two) + 1e-4, (one + two) * 0.9985)
        to = to / far[:, None]
        side = np.broadcast_to((b - a) if pole is None else np.asarray(pole, dtype=float), a.shape)
        side = side - (side * to).sum(1, keepdims=True) * to
        side = unit(side)
        along = (one**2 + far_**2 - two**2) / (2 * far_)
        knee = a + to * along[:, None] + side * np.sqrt(np.maximum(one**2 - along**2, 0))[:, None]
        finish = a + to * far_[:, None]
        keep = rotation[:, INDEX[end]].copy() if hold is None else hold
        hinge = unit(np.cross(knee - a, finish - knee))
        # Keep each bone's sideways axis on the hinge, whichever way it faced.
        for bone, start, stop in ((upper, a, knee), (lower, knee, finish)):
            along_ = unit(stop - start)
            x = hinge - (hinge * along_).sum(1, keepdims=True) * along_
            x = unit(x)
            self.aim(bone, np.stack([x, along_, np.cross(x, along_)], 2))
        self.aim(end, keep)
        if end.startswith("hand"):
            self.pronate(end[-1])

    def pronate(self, side, share=0.55):
        """Turns the forearm part of the way with its hand, or the wrist would wring like a cloth."""
        lower, hand = INDEX[f"lowerarm_{side}"], INDEX[f"hand_{side}"]
        rotation, rest = self.world()[0], self.body.rotation
        now = np.swapaxes(rotation[:, lower], 1, 2) @ rotation[:, hand] @ (rest[lower].T @ rest[hand]).T
        q = quaternion(now)
        twist = (np.degrees(2 * np.arctan2(q[:, 1], q[:, 3])) + 180) % 360 - 180
        turned = rotation[:, lower] @ matrix(turn(np.tile([0.0, 1, 0], (self.frames, 1)), share * twist))
        self.aim(NAMES[lower], turned, keep=(NAMES[hand],))

    # --- Feet ---

    def soles(self):
        """How low each foot reaches: {side: (frames,)}, from points under it."""
        rotation, position = self.world()
        out = {}
        for s in SIDES:
            low = []
            for bone, points in self.body.soles[s].items():
                i = INDEX[bone]
                low.append(np.einsum("fij,nj->fni", rotation[:, i], points)[:, :, 1] + position[:, i, 1:2])
            out[s] = np.concatenate(low, 1).min(1)
        return out

    def tread(self, side, ground, heel, yaw, knee, lift=0.0, toes=None):
        """Plants a foot and solves the leg to it.

        `ground` (frames, 2) is where the ankle stands, as x and z, when the
        foot is flat. `heel` is its pitch in degrees: above zero the foot rolls
        up over the ball with the toes left behind, below zero it rests on the
        heel. `knee` is the way the knee points.
        """
        body, n = self.body, self.frames
        ankle, ball = (body.position[INDEX[f"{b}_{side}"]] for b in ("foot", "ball"))
        rest_yaw = np.arctan2(ball[0] - ankle[0], ball[2] - ankle[2])
        straight = matrix(turn((0, 1, 0), -np.degrees(rest_yaw)))
        to_ball = straight @ (ball - ankle)
        back = np.array([0.0, -ankle[1], -0.030])
        heel, yaw, lift = (np.broadcast_to(np.asarray(v, dtype=float), n) for v in (heel, yaw, lift))
        pitch = matrix(turn((1, 0, 0), heel))
        spin = matrix(turn((0, 1, 0), yaw))
        pivot = np.where(heel[:, None] > 0, to_ball, back)
        ride = pivot - np.einsum("fij,fj->fi", pitch, pivot)
        at = np.einsum("fij,fj->fi", spin, ride)
        at[:, 0] += ground[:, 0]
        at[:, 1] += ankle[1] + lift
        at[:, 2] += ground[:, 1]
        flat = skeleton.axes(f"foot_{side}")
        self.reach(f"thigh_{side}", f"calf_{side}", f"foot_{side}", at, knee, hold=spin @ pitch @ flat)
        bent = np.maximum(heel, 0) if toes is None else np.broadcast_to(toes, n)
        self.aim(f"ball_{side}", spin @ matrix(turn((1, 0, 0), heel - bent)) @ skeleton.axes(f"ball_{side}"))
        return np.linalg.norm(self.at(f"foot_{side}") - at, axis=1).max()

    # --- Trunk and arms ---

    def carriage(self, pelvis, chest, head, shift=(0, 0, 0)):
        """Sets hips, back, neck and head from three (pitch, yaw, roll) curves in degrees.

        Pitch nods forward, yaw turns to his left, roll tips to his left.
        `shift` moves the hips from where they rest, in metres.
        """
        n = self.frames
        pelvis, chest, head = (np.stack([np.broadcast_to(np.asarray(v, dtype=float), n) for v in e], 1) for e in (pelvis, chest, head))
        shift = np.stack([np.broadcast_to(np.asarray(v, dtype=float), n) for v in shift], 1)
        self.move_hips(self.body.position[INDEX["pelvis"]] + shift, absolute=True)

        def facing(e):
            return matrix(turn((0, 1, 0), e[:, 1])) @ matrix(turn((1, 0, 0), e[:, 0])) @ matrix(turn((0, 0, 1), -e[:, 2]))

        for bone, e in (("pelvis", pelvis), ("spine_01", pelvis * 0.7 + chest * 0.3), ("spine_02", pelvis * 0.3 + chest * 0.7),
                        ("spine_03", chest), ("neck_01", chest * 0.45 + head * 0.55), ("Head", head)):
            self.aim(bone, facing(e) @ skeleton.axes(bone))
        self.chest = facing(chest)

    def arm(self, side, swing, out, elbow, inward=20.0, palm=0.0, wrist=0.0, shoulder=0.0):
        """Hangs an arm from the chest. All angles in degrees.

        `swing` lifts it forward, `out` away from the side, `elbow` bends it,
        `inward` turns the forearm across the body, `palm` rolls the hand
        (0 faces the thigh, 90 faces back or down), `wrist` closes the hand
        towards the forearm, `shoulder` shrugs.
        """
        n, way = self.frames, 1 if side == "l" else -1
        swing, out, elbow, inward, palm, wrist, shoulder = (
            np.broadcast_to(np.asarray(v, dtype=float), n) for v in (swing, out, elbow, inward, palm, wrist, shoulder))
        self.aim(f"clavicle_{side}", self.chest @ matrix(turn((0, 0, 1), way * shoulder)) @ self.body.rotation[INDEX[f"clavicle_{side}"]])
        hang = self.chest @ matrix(turn((1, 0, 0), -swing)) @ matrix(turn((0, 0, 1), way * out))
        upper = hang @ np.array([0, -1.0, 0])
        hinge = matrix(turn((0, 1, 0), -way * inward)) @ np.array([-1.0, 0, 0])
        hinge = np.einsum("fij,fj->fi", hang, hinge)
        spin = matrix(turn(hinge, elbow))
        lower = np.einsum("fij,fj->fi", spin, upper)
        self.aim(f"upperarm_{side}", np.stack([hinge, upper, np.cross(hinge, upper)], 2))
        self.aim(f"lowerarm_{side}", np.stack([hinge, lower, np.cross(hinge, lower)], 2))
        thumb = np.cross(hinge, lower)
        roll = matrix(turn(lower, way * palm))
        thumb = np.einsum("fij,fj->fi", roll, thumb)
        x = np.cross(lower, thumb)
        tip = matrix(turn(-way * thumb, wrist))
        self.aim(f"hand_{side}", tip @ np.stack([x, lower, thumb], 2))
        self.pronate(side)

    def curl(self, side, **fingers):
        """Closes fingers by degrees at each joint, from the slightly curled rest pose."""
        for finger, degrees in fingers.items():
            degrees = np.asarray(degrees, dtype=float)
            for joint, share in (("01", 0.8), ("02", 1.0), ("03", 0.7)):
                self.bend(f"{finger}_{joint}_{side}", degrees * share)

    def look(self, down=0.0, left=0.0):
        """Turns the eyes: down and to his left, in degrees."""
        for s in SIDES:
            rest = quaternion(self.body.rotation[PARENTS[INDEX[f"eye_{s}"]]].T @ self.body.rotation[INDEX[f"eye_{s}"]])
            q = multiply(turn((0, 1, 0), np.broadcast_to(left, self.frames)), turn((1, 0, 0), np.broadcast_to(down, self.frames)))
            self.local[:, INDEX[f"eye_{s}"]] = multiply(q, np.tile(rest, (self.frames, 1)))

    # --- Face ---

    def feel(self, **amounts):
        for name, amount in amounts.items():
            self.face[:, face.SHAPES.index(name)] = np.clip(amount, 0, 1)

    def blink(self, *moments, long=0.16):
        t = self.phase * self.seconds
        shut = np.zeros(self.frames)
        for moment in moments:
            shut = np.maximum(shut, np.clip(1.6 - np.abs(t - moment) / (long / 2) * 1.6, 0, 1))
        self.feel(blink_l=shut, blink_r=shut)

    # --- What the exporter reads ---

    @property
    def times(self):
        return self.phase * self.seconds

    @property
    def rotations(self):
        return {name: self.local[:, i] for i, name in enumerate(NAMES)}


# --- Cloth ---------------------------------------------------------------

def borrowed(name, body, library):
    """A library clip as it is, on this body, with the wrap hung over its legs."""
    doc, blob, _, clip = library.clips[name]
    seconds = max(float(glb.values(doc, blob, s["input"]).max()) for s in clip["samplers"])
    return drape.hang(Motion(name, body, seconds).borrow(library, name))
