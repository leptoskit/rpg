"""The doe's performances. Times are zero-based frames at 30 Hz."""

from math import cos, pi, sin, tau

import bpy
from goat_rig import pose
from quadruped import Gait

GAITS = {
    "walk": Gait(28, 506, 17, 53, 34, (7, 21, 0, 14)),
    "trot": Gait(18, 685, 8, 65, 38, (0, 9, 9, 0)),
    "run": Gait(16, 1088, 4, 66, 38, (10, 9, 1, 0), contact=((12, -20), (36, 35))),
}
LENGTHS = {
    "idle": 78,
    "ridge": 96,
    "chew": 72,
    "alert": 24,
    "watch": 54,
    **{k: v.frames for k, v in GAITS.items()},
    "bleat": 39,
    "brace": 67,
    "carried": 58,
    "sneeze": 43,
    "graze": 117,
    "descend": 45,
    "seek": 149,
    "settle": 99,
    "rest": 106,
}


def fade(f, a, b):
    t = min(1, max(0, (f - a) / (b - a)))
    return t * t * (3 - 2 * t)


def pulse(f, a, b, c):
    return fade(f, a, b) * (1 - fade(f, b, c))


def idle(f):
    breath = sin(tau * f / 78)
    listen = pulse(f, 29, 32, 40)
    return {
        "neck": 1.3 * breath,
        "head": -0.8 * breath,
        "turn": 3 * sin(tau * f / 78),
        "lift": (-6 * listen, 0),
        "ears": (-22 * listen, 0),
        "blink": pulse(f, 44, 46, 49),
        "body": (0, 0, breath * 2),
        "wag": 12 * pulse(f, 12, 16, 21),
    }


def ridge(f):
    # Four feet gathered on the ridge. One ear tracks a voice below while
    # the other stays on the tree line. The breath stops mid-inhalation.
    listen = pulse(f, 34, 38, 71)
    catch = pulse(f, 5, 22, 94)
    return {
        "body": (-23, 0, -8 + 2 * catch),
        "spine": 2,
        "neck": 18 + catch,
        "poll": 9,
        "head": -21,
        "ears": (34, -19 - 32 * listen),
        "lift": (12, -6 - 23 * listen),
        "turn": 10,
        "tail": -21,
        "tilt": -4,
        "feet": {(leg, s): ((x, -s * 32, 0), 0) for leg, x in (("fore", -52), ("hind", 64)) for s in (1, -1)},
    }


def chew(f):
    # Three off-centre bites, then an awfully long pause.
    phase = tau * f / 17
    bite = 1 - fade(f, 48, 52)
    swallow = pulse(f, 50, 57, 71)
    return {
        "jaw": (1 - cos(phase)) * 3.8 * bite,
        "grind": 5 * sin(phase) * bite,
        "neck": -3 * swallow,
        "head": 6 * swallow - 1.5 * (1 - cos(phase)) * bite,
        "turn": -9 * pulse(f, 26, 39, 69),
        "blink": pulse(f, 55, 58, 62),
        "beard": 4 * sin(phase) * bite,
        "lift": (0, -13 * pulse(f, 31, 34, 41)),
    }


def alert(f):
    rise = fade(f, 2, 8)
    snap = pulse(f, 3, 8, 15)
    return {
        "neck": 16 * rise + 6 * snap,
        "poll": 5 * rise + 2 * snap,
        "head": -14 * rise + 5 * snap,
        "turn": -19 * fade(f, 0, 7),
        "ears": (42 * fade(f, 0, 5), 35 * fade(f, 1, 6)),
        "lift": (9 * rise, 13 * rise),
        "body": (-13 * rise, 0, -5 * pulse(f, 0, 3, 10)),
        "beard": 13 * snap - 6 * pulse(f, 8, 12, 18),
        "tail": -13 * rise,
    }


def gait(rig, name, f):
    data = GAITS[name]
    t = f * tau / data.frames
    walk = name == "walk"
    stride = sin(t)
    bounce = cos(2 * t) if walk else -sin(2 * t)
    if name == "run":
        # Compress above the gathered hinds, uncoil, float, then catch
        # the weight on the forefeet. Tip the pelvis under the arched loin.
        gather = (1 + cos(t + 0.36)) / 2
        spring = pulse(f, 2, 6, 10)
        land = pulse(f, 7, 11, 15)
        feet = data.targets(rig.legs, f)
        flight = pulse(f, 5, 7, 9)
        poles = {}
        for key, ((x, y, z), angle) in feet.items():
            leg, side = key
            feet[key] = ((x, y, z + 67 * flight), angle + 16 * flight)
            # Carry the stifle below the flank on recovery, and keep the
            # elbows outside the hanging brisket as the forelegs tuck up.
            if leg == "hind":
                tuck = pulse((f + 7) % 16, 0, 5, 11)
                poles[key] = (
                    0.76 * tuck,
                    (-144 + 0.30 * x, 112 * side, 212),
                    (-248 + 0.74 * x, 111 * side, 133 + 0.54 * z),
                )
            else:
                tuck = pulse((f + 5) % 16, 0, 6, 11)
                poles[key] = (
                    0.84 * tuck,
                    (141 + 0.36 * x, 102 * side, 214),
                    (199 + 0.76 * x, 84 * side, 119 + z * 0.88),
                )
        return {
            "feet": feet,
            "poles": poles,
            "body": (-6 * gather, 0, -12 - 29 * gather + 28 * spring + 27 * flight - 6 * land),
            "croup": 17 * gather + 1.5 * spring - 6 * land,
            "spine": -31 * gather + 3 * spring + 5 * land,
            "neck": -22 + 14 * gather - 8 * spring,
            "head": 7 + 7 * spring + 3 * land,
            "tail": -12 - 12 * sin(t - 0.26),
            "ears": (-32, -37),
            "lift": (-14 * sin(t - 1), -16 * sin(t - 0.68)),
            "beard": 17 * sin(t + 0.88),
        }
    return {
        "feet": data.targets(rig.legs, f),
        "body": (0, (9 if walk else 4) * stride, (-6 if walk else -11) + (5 if walk else 15) * bounce),
        "lean": 2.3 * stride,
        "neck": (-8 if walk else -13) + 2.4 * sin(2 * t),
        "head": 4 - 1.5 * sin(2 * t),
        "wag": 10 * stride,
        "tail": 4 + 5 * cos(2 * t),
        "beard": 5 * bounce,
        "lift": (3 * stride, -3 * stride),
        "turn": 2 * cos(t),
    }


def play(rig, name, f):
    if name in GAITS:
        controls = gait(rig, name, f)
    else:
        controls = {
            "idle": idle,
            "ridge": ridge,
            "chew": chew,
            "alert": alert,
            "watch": lambda _: alert(24),
            "bleat": bleat,
            "brace": brace,
            "carried": carried,
            "sneeze": sneeze,
            "graze": graze,
            "descend": descend,
            "seek": seek,
            "settle": settle,
            "rest": rest,
        }[name](f)
    pose(rig, **controls)


def animate(rig):
    """Bake only the deform skeleton. The last sample closes each loop."""
    sc = bpy.context.scene
    sc.render.fps = 30
    sc.frame_start = 0
    sc.frame_end = max(LENGTHS.values())
    ad = rig.obj.animation_data_create()
    actions = {}
    for name, n in LENGTHS.items():
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        ad.action = act
        for f in range(n + 1):
            play(rig, name, f)
            for b in rig.obj.pose.bones:
                for channel in ("location", "rotation_quaternion"):
                    b.keyframe_insert(channel, frame=f, group=b.name)
        actions[name] = act
    ad.action = actions["idle"]
    sc.frame_set(0)
    return actions


def bleat(f):
    p = ridge(0)
    breath = pulse(f, 1, 8, 14)
    call = fade(f, 7, 11) * (1 - fade(f, 26, 32))
    p.update(
        jaw=call * (15 + 1.5 * sin(2.3 * f)),
        neck=18 - 3 * breath,
        head=-21 + 14 * call,
        beard=-8 * call + 3 * breath,
        blink=0.48 * call,
        ears=(34, -19 - 19 * call),
    )
    return p


def carried(f):
    # Uko has her sternum against his forearm. The four hooves hang at
    # different angles. The sneeze belongs to this pose, not the ground idle.
    return {
        "body": (0, 0, 60),
        "neck": -11,
        "head": -7,
        "turn": -9,
        "tail": -18,
        "ears": (-21, -28),
        "lift": (-19, -10),
        "blink": pulse(f, 31, 36, 42),
        "feet": {
            ("fore", 1): ((42, 0, 34), 23),
            ("fore", -1): ((15, 0, 36), 19),
            ("hind", 1): ((-34, 0, 14), 26),
            ("hind", -1): ((-51, 0, 22), 27),
        },
    }


def sneeze(f):
    p = carried(0)
    wind = pulse(f, 1, 14, 18)
    blast = pulse(f, 14, 18, 28)
    after = pulse(f, 21, 29, 42)
    p.update(
        neck=-11 + 12 * wind - 19 * blast + 3 * after,
        poll=7 * wind - 10 * blast,
        head=-7 + 6 * wind - 24 * blast,
        blink=pulse(f, 12, 16, 25),
        ears=(-21 - 30 * blast, -28 - 38 * blast),
        jaw=11 * blast,
        beard=29 * pulse(f, 17, 21, 29) - 12 * blast,
        body=(0, 0, 60 + 5 * wind - 14 * blast),
    )
    return p


def brace(f):
    # The rope pulls towards +X. Leave each hoof where it started and sit back.
    tug = fade(f, 1, 13) * (1 - fade(f, 50, 66))
    check = pulse(f, 19, 24, 38)
    return {
        "body": (-78 * tug - 11 * check, 0, -42 * tug),
        "neck": -22 * tug,
        "poll": 3 * tug,
        "head": 11 * tug,
        "ears": (-44 * tug, -37 * tug),
        "tail": -21 * tug,
        "spine": -3 * tug,
        "turn": -8 * check,
        "blink": 0.52 * pulse(f, 9, 12, 17),
    }


def graze(f):
    lower = fade(f, 0, 28) * (1 - fade(f, 87, 117))
    nibble = pulse(f, 33, 46, 83)
    return {
        "neck": -69 * lower,
        "poll": -26 * lower,
        "head": 28 * lower + 1.8 * sin(f * 0.41) * nibble,
        "body": (24 * lower, 0, -38 * lower),
        "jaw": (3 + 3 * cos(f * 0.63)) * nibble,
        "turn": 10 * sin(tau * f / 117) * lower,
        "beard": 11 * lower,
        "tail": 6 * nibble,
    }


def descend(f):
    # A short drop from the last ledge. Origin changes levels while airborne.
    p = ridge(0)
    gather = pulse(f, 0, 13, 19)
    low = pulse(f, 22, 29, 42)
    air = pulse(f, 14, 22, 32)
    leave = fade(f, 14, 31)
    for key in ("neck", "poll", "head", "turn", "tilt", "tail", "spine"):
        p[key] *= 1 - leave
    p["body"] = (-23 * (1 - leave) - 22 * gather, 0, -8 * (1 - leave) - 53 * gather - 60 * low + 18 * air)
    p["neck"] -= 19 * fade(f, 0, 11) * (1 - fade(f, 26, 43))
    p["spine"] -= 9 * air
    p["head"] -= 8 * air
    p["ears"] = (34 * (1 - leave), -19 * (1 - leave))
    p["lift"] = (12 * (1 - leave), -6 * (1 - leave))
    for key, ((x, y, _), _) in p["feet"].items():
        front = key[0] == "fore"
        step = fade(f, 13 if front else 17, 27 if front else 31)
        tuck = pulse(f, 13, 18, 27) if front else pulse(f, 17, 24, 31)
        p["feet"][key] = ((x * (1 - step) + (72 if front else -66) * tuck, y * (1 - step), 86 * tuck), 32 * tuck)
    return p


def seek(f):
    left = pulse(f, 8, 32, 65)
    right = fade(f, 56, 81) * (1 - fade(f, 111, 149))
    listen = pulse(f, 90, 97, 125)
    return {
        "turn": 34 * left - 41 * right,
        "tilt": 5 * listen,
        "ears": (25 * left, -17 * left + 30 * right),
        "neck": 6 * left - 13 * right - 6 * listen,
        "head": -5 * left - 11 * listen,
        "lift": (-10 * right, -13 * right),
        "tail": -25 * pulse(f, 0, 84, 149),
        "blink": pulse(f, 117, 122, 130),
    }


def settle(f):
    fold = fade(f, 11, 40)
    sink = fade(f, 37, 62)
    rest = fade(f, 58, 99)
    tuck = pulse(f, 4, 32, 69)
    feet = {}
    poles = {}
    for s in (1, -1):
        fore = fade(f, 9 + 4 * s, 33 + 4 * s)
        hind = fade(f, 32 + 4 * s, 57 + 4 * s)
        feet["fore", s] = ((-93 * fore, s * 17 * fore, 60 * sin(pi * fore) + 4 * fore), 123 * fore)
        feet["hind", s] = ((107 * hind, s * 43 * hind, 37 * sin(pi * hind) + 7 * hind), -44 * hind)
        poles["fore", s] = (fore, (146, 100 * s, 108 + 52 * (1 - sink)), (215, 94 * s, 24))
        poles["hind", s] = (hind, (-136, 124 * s, 109), (-228, 112 * s, 24))
    return {
        "body": (-28 * tuck, 0, -38 * fold - 104.5 * sink),
        "spine": -16 * fold + 16 * sink,
        "neck": -10 * tuck - 48 * rest,
        "poll": -22 * rest,
        "head": 7 * tuck + 26 * rest,
        "tail": -51 * fold,
        "beard": 18 * rest,
        "turn": 10 * fold + 19 * rest,
        "ears": (-24 * fold, -19 * fold),
        "lift": (-25 * fold, -25 * fold),
        "blink": fade(f, 78, 98),
        "feet": feet,
        "poles": poles,
    }


def rest(f):
    p = settle(99)
    p["neck"] += 0.8 * sin(tau * f / 106)
    return p
