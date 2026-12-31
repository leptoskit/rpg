"""What the crab does: each clip gives a pose for every key, and the pose is solved into the turn of every joint.

Sixty keys a second. A crab walks sideways: the legs that lead reach out and pull, and the legs that trail push. At a
walk all eight legs step, four at a time. At a run the last pair is carried in the air and it goes on six, three at a
time, with both sets off the ground between steps (Burrows and Hoyle 1973; Blickhan and Full 1987).

Places are (left, forward, up) in centimetres. Seen from above, a turn to its left is a turn the other way to the
one that `spin` makes about `up`, since left, forward and up are a left hand.
"""

from math import cos, pi, sin, tau

import anatomy as an
import numpy as np
from rig import STILL, about, between, degrees, move, spin, then

FPS = 60
GROUND = -an.RIDE
LEFT, RIGHT = 1, -1
LEGS = tuple(an.LEGS)

# Frames in a stride, centimetres in a stride, the share of it that a foot is down, and how high a foot is carried.
WALK = (24, 4.8, 0.625, 0.55)
RUN = (10, 12.0, 0.30, 1.0)
# Frames in a stride of a turn on the spot, the degrees it turns in one, the share that a foot is down, and its lift.
TURN = (20, 40.0, 0.6, 0.45)
# Where it has to stop before its hole, and how many keys it takes to go down it.
HOLE = 7.5
DIVE = 20
# Coming out: the key by which its eyes are over the rim, the key it begins to climb at, and the last key.
RISE, WATCH, EMERGE = 22, 66, 112
# How far down its middle is while it watches, and how far its front is tipped up, in degrees.
PEER = (5.4, 14.0)
# Where the tip of a finger has to be for the big claw to take hold of it, from the crab's own middle on the ground,
# and the way the finger lies from its tip: he points down at the crab from in front of it.
FINGER = np.array([-0.8, 3.9, 3.4])
KNUCKLE = np.array([0.0, 0.30, 0.954])
# How far from the finger's tip the claw shuts on it.
NIP = 0.5


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def stroke(start, end, frame):
    return ease((frame - start) / (end - start))


def blend(a, b, t):
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def mix(a, b, t):
    """Part of the way from one claw's pose to another's."""
    return {key: blend(a[key], b[key], t) for key in a}


class Stage:
    """The crab at rest, and the poses that the clips are built from."""

    def __init__(self, skeleton):
        self.skeleton = skeleton
        self.neutral = skeleton.tips()

    def claw(self, side, **given):
        """A claw's pose on the body: its wrist, the way its palm points and its broad side faces, how far it is
        open in degrees, and the side its elbow is on. What is not given is as it is at rest.

        A palm that is pointed a new way is swung there by the shortest turn, so the wrist is not twisted."""
        claw = self.skeleton.claws[side]
        wrist, along, broad = claw.rest()
        full = {"wrist": wrist, "along": along, "broad": broad, "gape": 0.0, "pole": claw.pole}
        full.update({key: np.asarray(value, float) for key, value in given.items()})
        if "along" in given and "broad" not in given:
            full["broad"] = between(along, full["along"]) @ broad
        return full

    def carry(self, carried, claw):
        """A claw's pose in the world, from its pose on the body."""
        turn = carried[0]
        return {
            "wrist": move(carried, claw["wrist"]),
            "along": turn @ claw["along"],
            "broad": turn @ claw["broad"],
            "gape": float(claw["gape"]),
            "pole": turn @ claw["pole"],
        }

    def pose(self, carried=STILL, tips=None, claws=None, eyes=None, world=None):
        """A whole pose. Tips that are not given stay planted where they stand at rest. `claws` are on the body,
        and `world` are claws that are given in the world instead."""
        claws, world = claws or {}, world or {}
        return {
            "body": carried,
            "tips": {**self.neutral, **(tips or {})},
            "claws": {
                side: world.get(side) or self.carry(carried, claws.get(side) or self.claw(side))
                for side in (LEFT, RIGHT)
            },
            "eyes": {side: (eyes or {}).get(side, np.eye(3)) for side in (LEFT, RIGHT)},
        }


# --- Standing and walking ------------------------------------------------


def blink(frame, at, side):
    """An eye dips on its stalk and comes back."""
    return degrees(f=24 * (stroke(at, at + 5, frame) - stroke(at + 7, at + 14, frame)), side=side)


def idle(stage, frame):
    """It stands and watches. An eye dips, then the other, and the small claw carries sand to its mouth twice."""
    eyes = {LEFT: blink(frame, 28, LEFT), RIGHT: blink(frame, 96, RIGHT)}
    claw = stage.claw(LEFT)
    down = stage.claw(LEFT, wrist=(2.2, 2.9, 1.7), along=(-0.45, 0.50, -0.74), gape=24.0)
    mouth = stage.claw(LEFT, wrist=(1.9, 2.3, 2.5), along=(-0.90, -0.10, 0.42), gape=4.0)
    for start in (40, 84):
        claw = mix(claw, down, stroke(start, start + 9, frame) - stroke(start + 28, start + 40, frame))
        claw = mix(claw, mouth, stroke(start + 12, start + 22, frame) - stroke(start + 28, start + 40, frame))
    return stage.pose(eyes=eyes, claws={LEFT: claw})


def step(phase, duty, sweep, lift):
    """Where a foot is in its stride, along the way it goes and above the ground.

    While it is down it goes back at the speed of the ground. In the air it leaves and lands at that speed too.
    """
    if phase < duty:
        return sweep * (0.5 - phase / duty), 0.0
    q = (phase - duty) / (1 - duty)
    slope = -sweep / duty * (1 - duty)
    q2, q3 = q * q, q * q * q
    along = (2 * q3 - 3 * q2 + 1) * -0.5 * sweep + (q3 - 2 * q2 + q) * slope + (3 * q2 - 2 * q3) * 0.5 * sweep
    return along + (q3 - q2) * slope, lift * sin(pi * q) ** 2


def sets(way, wave=0.0):
    """When each leg begins its step: a leg steps with the one across from its neighbour."""
    lag = {}
    for i, leg in enumerate(LEGS):
        for side in (LEFT, RIGHT):
            lag[leg, side] = (0.0 if (i % 2 == 0) == (side == way) else 0.5) + wave * i
    return lag


def gait(stage, frame, way, timing, lag, carried, shift=None, up=()):
    """The tips of the legs for one key of a stride. Legs in `up` are carried in the air, on the body."""
    period, stride, duty, lift = timing
    tips = {}
    for (leg, side), rest in stage.neutral.items():
        if leg in up:
            tips[leg, side] = move(carried, AIR[leg] * [side, 1, 1])
            continue
        along, high = step((frame / period + lag[leg, side]) % 1, duty, stride * duty, lift)
        tips[leg, side] = rest + [way * along, 0, high] + (0 if shift is None else shift.get(leg, 0))
    return tips


# Where a leg's tip is held when it is carried over the back, and when the legs are drawn in to go down a hole.
AIR = {"p5": np.array([3.3, -3.4, 2.5])}
# It goes down sideways, so the legs are drawn in from the front and the back and not from the sides.
TUCK = {
    "p2": np.array([5.1, 1.35, 0.5]),
    "p3": np.array([5.0, 0.2, 0.3]),
    "p4": np.array([4.9, -0.9, 0.3]),
    "p5": np.array([4.0, -1.6, 0.6]),
}


# Where they are held while it waits in the mouth of its hole: under it, against the wall.
DEN = {
    "p2": np.array([2.7, 2.6, -1.7]),
    "p3": np.array([3.0, 0.3, -2.2]),
    "p4": np.array([2.9, -1.2, -2.2]),
    "p5": np.array([2.2, -2.3, -1.6]),
}
# How a leg comes out of the hole: each step's share of the climb, and how far short of its place the first one lands.
# The legs that lead take two steps, because the first cannot reach. The ones that trail are drawn out last.
LEAD = {
    "p2": (((0.00, 0.22), (0.50, 0.75)), 5.2),
    "p3": (((0.03, 0.25), (0.52, 0.78)), 5.0),
    "p4": (((0.12, 0.36), (0.66, 0.90)), 4.5),
    "p5": (((0.16, 0.40), (0.70, 0.94)), 4.5),
}
TRAIL = {"p2": (0.45, 0.72), "p3": (0.50, 0.78), "p4": (0.62, 0.90), "p5": (0.68, 0.96)}


def walk(stage, frame, way):
    """Eight legs, four at a time, at 0.12 m/s. The body hardly rises: a walking crab swings over its feet."""
    period = WALK[0]
    bob = 0.03 * cos(2 * tau * frame / period)
    sway = about((0, 0, 2.0), degrees(f=-1.5 * way * sin(tau * frame / period)))
    carried = then(sway, (np.eye(3), np.array([0, 0, bob])))
    return stage.pose(carried, gait(stage, frame, way, WALK, sets(way, 0.035), carried))


def turn(stage, frame, way):
    """It turns on the spot on eight legs, four at a time, at 120 degrees a second.

    The game turns the model, and each foot that is down goes round the other way under it.
    """
    period, sweep, duty, lift = TURN
    lag = sets(way)
    tips = {}
    for (leg, side), rest in stage.neutral.items():
        along, high = step((frame / period + lag[leg, side]) % 1, duty, sweep * duty, lift)
        tips[leg, side] = degrees(z=-way * along) @ rest + [0, 0, high]
    return stage.pose((np.eye(3), np.array([0, 0, 0.03 * cos(2 * tau * frame / period)])), tips)


def running(stage, frame, way):
    """The body and the tips at a run: six legs, three at a time, the last pair in the air, the leading side high."""
    period = RUN[0]
    bounce = 0.09 * cos(2 * tau * frame / period)
    carried = then(about((0, 0, 2.0), degrees(f=-7.0 * way)), (np.eye(3), np.array([0, 0, 0.22 + bounce])))
    # At a run the front legs are gathered in, or they could not reach their stride.
    return carried, gait(stage, frame, way, RUN, sets(way), carried, {"p2": np.array([0, -0.6, 0])}, up=("p5",))


def run(stage, frame, way):
    carried, tips = running(stage, frame, way)
    return stage.pose(carried, tips, claws=tucked(stage))


def tucked(stage):
    """The claws drawn in against the face, as it holds them to run."""
    return {
        LEFT: stage.claw(LEFT, wrist=(2.05, 2.45, 2.15), along=(-0.70, 0.45, -0.55)),
        RIGHT: stage.claw(RIGHT, wrist=(-2.75, 2.45, 2.35), along=(0.80, 0.42, -0.43)),
    }


def dive(stage, frame, way):
    """From a run, into a hole whose middle is `HOLE` to its side: it tips in leading side first and draws in its legs.

    The model stays where it is, and the crab goes across and down. By the last key it is 9 cm down.
    """
    t = frame / DIVE
    across = way * HOLE * (1 - (1 - min(1.0, 1.25 * t)) ** 2)
    down = 9.0 * ease((t - 0.30) / 0.70)
    roll = 42 * stroke(0.12, 0.60, t) - 7 * (1 - stroke(0, 0.3, t))
    turned = about((0, 0, 2.0), degrees(f=roll * way))
    high = (0.22 + 0.09 * cos(2 * tau * frame / RUN[0])) * (1 - t)
    carried = then(turned, (np.eye(3), np.array([across, 0, high - down])))
    _, stepping = running(stage, frame, way)
    drawn = stroke(0.20, 0.65, t)
    tips = {}
    for (leg, side), tip in stepping.items():
        if leg in AIR:
            # The pair that was carried is folded down from where it was held.
            tips[leg, side] = move(carried, blend(AIR[leg], TUCK[leg], drawn) * [side, 1, 1])
            continue
        # The others go on running, as far as the hole, until they are drawn in.
        tips[leg, side] = blend(tip + [across, 0, 0], move(carried, TUCK[leg] * [side, 1, 1]), drawn)
    fold = 70 * stroke(0.15, 0.55, t)
    eyes = {side: degrees(f=fold, side=side) for side in (LEFT, RIGHT)}
    return stage.pose(carried, tips, claws=tucked(stage), eyes=eyes)


def _climb(frame, way):
    """Where the body is as it comes out of a hole to its `way`: down the hole, in its mouth, and then out."""
    rise = stroke(0, RISE, frame)
    out = (frame - WATCH) / (EMERGE - WATCH)
    deep, tipped = PEER
    down = 9.0 - (9.0 - deep) * rise - deep * ease(out / 0.6)
    across = -way * HOLE * (1 - ease((out - 0.10) / 0.80))
    # It lies on its side in the hole, levels to look out, and leans out of the hole as it climbs.
    roll = 42 * (1 - rise) + 16 * sin(pi * min(1.0, max(0.0, out / 0.85))) ** 2
    pitch = tipped * (rise - ease(out / 0.5))
    # While it watches it turns a little, one way and the other.
    watched = min(1.0, max(0.0, (frame - RISE) / (WATCH - RISE)))
    look = 6 * sin(tau * watched) * sin(pi * watched)
    turned = about((0, 0, 2.0), degrees(x=pitch, f=-roll * way, z=look))
    return then(turned, (np.eye(3), np.array([across, 0, -down])))


def emerge(stage, frame, way):
    """Out of a hole whose middle is `HOLE` to its other side, to stand at the model's origin.

    It begins where `dive` to the other side ends. Its eyes come up over the rim first, it watches, and then it
    climbs out sideways: the legs that lead reach out and pull, and the others are drawn out after them.
    """
    carried = _climb(frame, way)
    rise = stroke(0, RISE, frame)
    out = (frame - WATCH) / (EMERGE - WATCH)
    tips = {}
    for (leg, side), stands in stage.neutral.items():
        held = blend(TUCK[leg], DEN[leg], rise) * [side, 1, 1]
        tip = move(carried, held)
        steps, short = LEAD[leg] if side == way else ((TRAIL[leg],), 0.0)
        for i, (start, end) in enumerate(steps):
            if out <= start:
                break
            lands = stands - (0 if i == len(steps) - 1 else [way * short, 0, 0])
            came = move(_climb(WATCH + start * (EMERGE - WATCH), way), held) if i == 0 else tip
            reach = ease((out - start) / (end - start))
            tip = blend(came, lands, reach) + [0, 0, 1.3 * sin(pi * reach) ** 2]
        tips[leg, side] = tip
    # The eyes are up before the shell is, and look about while it waits.
    fold = 70 * (1 - stroke(5, 19, frame))
    watched = min(1.0, max(0.0, (frame - RISE) / (WATCH - RISE)))
    lean = 9 * sin(2 * tau * watched) * sin(pi * watched)
    # Both blinks are over before the watch ends, so the game can play the watch again from `RISE` to wait longer.
    eyes = {
        side: degrees(f=fold, side=side) @ degrees(f=lean) @ blink(frame, RISE + 20 + 9 * side, side)
        for side in (LEFT, RIGHT)
    }
    # The claws are held low while it waits, or they would show over the rim before its eyes do.
    low = {
        LEFT: stage.claw(LEFT, wrist=(1.9, 2.0, 1.2), along=(-0.62, 0.30, -0.72)),
        RIGHT: stage.claw(RIGHT, wrist=(-2.5, 2.1, 1.2), along=(0.66, 0.26, -0.70)),
    }
    drawn, loose = tucked(stage), ease((out - 0.45) / 0.5)
    claws = {side: mix(mix(drawn[side], low[side], rise), stage.claw(side), loose) for side in (LEFT, RIGHT)}
    return stage.pose(carried, tips, claws=claws, eyes=eyes)


# --- Claws ---------------------------------------------------------------


def reared(much, sway=0.0):
    """The body lifted at the front, turning on its hind legs."""
    turned = about((0, -1.3, 1.6), degrees(x=22 * much + sway))
    return then(turned, (np.eye(3), np.array([0, -0.25 * much, 0.25 * much])))


def raised(stage, wave=0.0, gape=0.0):
    """Both claws held up, out and open, the big one highest. Their flat sides face him, to look as big as it can."""
    return {
        LEFT: stage.claw(
            LEFT,
            wrist=(2.4, 1.8, 3.5 + 0.3 * wave),
            along=(0.45, 0.30, 0.84),
            broad=(-0.85, 0.35, 0.30),
            gape=34.0 + gape,
            pole=(1, -0.5, -0.6),
        ),
        RIGHT: stage.claw(
            RIGHT,
            wrist=(-2.8, 1.9, 3.85 - 0.3 * wave),
            along=(-0.42, 0.30, 0.86),
            broad=(0.85, 0.35, 0.30),
            gape=38.0 - gape,
            pole=(-1, -0.5, -0.6),
        ),
    }


def claws_up(stage, frame):
    """It rears and throws up its claws. The last key is the first of `threat`."""
    much = stroke(0, 16, frame) + 0.08 * sin(pi * stroke(10, 24, frame))
    up, rise = raised(stage), stroke(2, 18, frame)
    claws = {side: mix(stage.claw(side), up[side], rise) for side in (LEFT, RIGHT)}
    return stage.pose(reared(much), claws=claws)


def threat(stage, frame):
    """It holds its claws up at him, and they rise and fall and open and shut a little."""
    beat = tau * frame / 72
    eyes = {LEFT: blink(frame, 50, LEFT)}
    return stage.pose(reared(1.0, 1.2 * sin(beat)), claws=raised(stage, sin(2 * beat), 5 * sin(2 * beat)), eyes=eyes)


def taking(claw, grip, along, broad):
    """Where a claw's wrist has to be for what it holds to be at `grip`, with its palm turned as given."""
    along, broad = np.asarray(along, float), np.asarray(broad, float)
    along = along / np.linalg.norm(along)
    broad = broad - along * (broad @ along)
    broad /= np.linalg.norm(broad)
    return grip - np.stack([along, broad, np.cross(along, broad)], 1) @ claw.bite, along, broad


def pinch(stage, frame):
    """From `threat`, the big claw strikes at `FINGER` and shuts on it. The last key is held."""
    claw = stage.skeleton.claws[RIGHT]
    strike, shut = stroke(0, 9, frame), stroke(8, 13, frame)
    carried = then(reared(1.0 - 0.45 * strike), (np.eye(3), np.array([0, 0.35 * strike, 0])))
    up = stage.carry(carried, raised(stage)[RIGHT])
    # The claw comes down from where it was held, and its two fingers shut across his.
    grip = FINGER + [0, 0, GROUND] + NIP * KNUCKLE
    reach = grip - up["wrist"] + [0.5, -0.3, 0]
    along = reach - KNUCKLE * (reach @ KNUCKLE)
    _, rest_along, rest_broad = claw.rest()
    thin = np.cross(along, between(rest_along, along) @ rest_broad)
    wrist, along, broad = taking(claw, grip, along, np.cross(np.sign(thin @ KNUCKLE) * KNUCKLE, along))
    shut_on = {
        "wrist": wrist,
        "along": along,
        "broad": broad,
        "gape": 40.0 - 14 * shut,
        "pole": np.array([-1, -0.4, 0.3]),
    }
    up["gape"] += 6 * sin(pi * strike)
    return stage.pose(carried, claws={LEFT: raised(stage)[LEFT]}, world={RIGHT: mix(up, shut_on, strike)})


def hang(stage, frame):
    """It hangs from a finger by its big claw, swings, and paddles the air. What it holds is at the model's origin."""
    claw = stage.skeleton.claws[RIGHT]
    beat = tau * frame / 90
    grip = np.array([0, 0, GROUND])
    swing = about(grip, spin(np.radians([7 * sin(3 * beat), 0, 0])) @ spin(np.radians([0, 0, 9 * sin(beat)])))
    wrist, along, broad = taking(claw, grip, (0, 0.18, 1), (0, 1, 0))
    # The body hangs from its shoulder, with its weight under what it holds.
    weight = np.array([0, -0.1, 2.6]) - claw.shoulder
    hung = spin(0.8 * _vector(weight, [0.25, -0.2, -1]))
    drop = np.array([0.22, -0.05, -0.97])
    shoulder = wrist + 0.94 * sum(claw.lengths) * drop / np.linalg.norm(drop)
    carried = then((hung, shoulder - hung @ claw.shoulder), swing)
    tips = {}
    for i, ((leg, side), rest) in enumerate(stage.neutral.items()):
        paddle = 4 * beat + 1.7 * i
        limp = rest * [0.82, 0.9, 1] + [0, 0, 0.9]
        reach = 0.4 if leg == "p2" else 0.7
        tips[leg, side] = move(carried, limp + [reach * side * cos(paddle), 0.3 * sin(paddle + 1), 0.6 * sin(paddle)])
    held = {"wrist": move(swing, wrist), "along": swing[0] @ along, "broad": swing[0] @ broad, "gape": 16.0}
    held["pole"] = carried[0] @ claw.pole
    wave = stage.claw(LEFT, wrist=(2.4, 2.2, 2.9), along=(0.1, 0.75, 0.65), gape=18 + 14 * sin(5 * beat))
    eyes = {LEFT: blink(frame, 20, LEFT), RIGHT: blink(frame, 61, RIGHT)}
    return stage.pose(carried, tips, claws={LEFT: wave}, world={RIGHT: held}, eyes=eyes)


def _vector(a, b):
    """The turn that points `a` along `b`, as a vector to spin about."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    axis = np.cross(a, b)
    sine = np.linalg.norm(axis)
    return axis / sine * np.arctan2(sine, a @ b)


def finger(clip, frame):
    """Where his finger has to be for a clip: its tip, and the way it lies from its tip. None, if he is not in it."""
    if clip == "pinch":
        return FINGER + [0, 0, GROUND], KNUCKLE
    if clip == "hang":
        # He holds it level, and the crab swings under it.
        lies = np.array([-1.0, 0, 0])
        return np.array([0, 0, GROUND]) - NIP * lies, lies
    return None


# How fast the game turns the crab to its left while it plays a clip, in degrees a second.
SPIN = {"turn_left": TURN[1] * FPS / TURN[0], "turn_right": -TURN[1] * FPS / TURN[0]}
# Each clip: its last key, whether it goes round, how fast the game moves it to the crab's left, and its pose.
CLIPS = {
    "idle": (150, True, 0.0, idle),
    "turn_left": (TURN[0], True, 0.0, lambda stage, frame: turn(stage, frame, LEFT)),
    "turn_right": (TURN[0], True, 0.0, lambda stage, frame: turn(stage, frame, RIGHT)),
    "walk_left": (WALK[0], True, WALK[1] * FPS / WALK[0] / 100, lambda stage, frame: walk(stage, frame, LEFT)),
    "walk_right": (WALK[0], True, -WALK[1] * FPS / WALK[0] / 100, lambda stage, frame: walk(stage, frame, RIGHT)),
    "run_left": (RUN[0], True, RUN[1] * FPS / RUN[0] / 100, lambda stage, frame: run(stage, frame, LEFT)),
    "run_right": (RUN[0], True, -RUN[1] * FPS / RUN[0] / 100, lambda stage, frame: run(stage, frame, RIGHT)),
    "dive_left": (DIVE, False, 0.0, lambda stage, frame: dive(stage, frame, LEFT)),
    "dive_right": (DIVE, False, 0.0, lambda stage, frame: dive(stage, frame, RIGHT)),
    "emerge_left": (EMERGE, False, 0.0, lambda stage, frame: emerge(stage, frame, LEFT)),
    "emerge_right": (EMERGE, False, 0.0, lambda stage, frame: emerge(stage, frame, RIGHT)),
    "claws_up": (24, False, 0.0, claws_up),
    "threat": (72, True, 0.0, threat),
    "pinch": (18, False, 0.0, pinch),
    "hang": (90, True, 0.0, hang),
}
