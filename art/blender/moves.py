"""The boy's first clips: how an eight-year-old stands, walks, creeps, runs, squats and carries.

An adult's walk slowed or shrunk still reads as an adult. A child takes short
quick steps, bounces, lets the arms fly and never holds the head quite still.
Each gait here is written as curves over one stride, from the left foot's
landing to its next one, and the feet are planted from those curves.
"""

import numpy as np

import clips
import face
from clips import Motion
from drape import hang

TAU = 2 * np.pi


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def curve(phase, *keys):
    """A smooth closed curve through (phase, value) keys within one stride."""
    at = np.array([k for k, _ in keys], dtype=float)
    value = np.array([v for _, v in keys], dtype=float)
    p = np.mod(phase, 1.0)
    i = np.searchsorted(at, p, side="right") - 1
    j = (i + 1) % len(at)
    a, b = at[i], np.where(j == 0, at[j] + 1, at[j])
    a = np.where(i < 0, at[-1] - 1, a)
    return value[i] + (value[j] - value[i]) * ease((np.where(i < 0, p, p) - a) / (b - a))


def gait(motion, strides, stride, planted, width, lift, heel, toe_out=6.0, knee_out=0.10, ahead=0.0, tip=0.0):
    """Walks both feet through `strides` strides on the spot.

    `stride` is the ground covered by one left and one right step, `planted`
    the share of it each foot spends down, `heel` the foot's pitch as keys over
    the stride, and `tip` a pitch that is always there, for walking on toes.
    """
    motion.speed = stride * strides / motion.seconds
    miss = 0
    for side, offset, way in (("l", 0.0, 1), ("r", 0.5, -1)):
        p = np.mod(motion.phase * strides + offset, 1.0)
        reach = stride * planted / 2
        swing = np.clip((p - planted) / (1 - planted), 0, 1)
        # Down: the ground carries it back. Up: it swings through and lands at the ground's speed.
        s, pace = swing, -stride * (1 - planted)
        fly = ((2 * s**3 - 3 * s**2 + 1) * -reach + (s**3 - 2 * s**2 + s) * pace
               + (-2 * s**3 + 3 * s**2) * reach + (s**3 - s**2) * pace)
        z = np.where(p < planted, reach - stride * p, fly) + ahead
        up = lift * np.sin(np.pi * swing) ** 1.5
        x = way * (width / 2 + 0.012 * np.sin(np.pi * swing))
        pitch = tip + curve(p, *heel)
        toes = np.where(p < planted, np.maximum(pitch, 0), np.maximum(pitch, 0) * (1 - ease(swing * 2.5)) + tip * 0.6 * ease(swing * 2.5))
        knee = np.stack([np.full(motion.frames, way * knee_out), np.zeros(motion.frames), np.ones(motion.frames)], 1)
        hips = motion.body.position[clips.INDEX["pelvis"], 2]
        miss = max(miss, motion.tread(side, np.stack([np.broadcast_to(x, p.shape), z + hips], 1), pitch, way * toe_out, knee, up, toes))
    print(f"{motion.name}: {motion.speed:.2f} m/s, {strides * 120 / motion.seconds:.0f} steps a minute, feet miss by at most {miss * 1000:.1f} mm")


def loose(motion, more=0.0):
    """Open hands, fingers a little curled, as they hang by themselves."""
    for s in "lr":
        motion.curl(s, thumb=4 + more, index=8 + more, middle=13 + more, ring=17 + more, pinky=19 + more)


def walk(body):
    """Quick, bouncy, chest up, arms loose, always looking at something."""
    m = Motion("walk", body, 1.64)
    p = m.phase * 2  # two strides, so left and right swings need not be twins
    c = lambda shift, times=1: np.cos(TAU * times * (p - shift))
    slow = np.cos(TAU * (m.phase - 0.15))
    m.carriage(
        pelvis=(3 + 1.5 * c(0.1, 2), -9 * c(0.02), -5.0 * c(0.20)),
        chest=(-1 + 2.0 * c(0.16, 2), 10 * c(0.05), 4.0 * c(0.24)),
        head=(2 + 2.2 * c(0.24, 2), 3 * c(0.10) + 9 * slow, 2.5 * c(0.34) + 3 * slow),
        shift=(0.015 * c(0.28), -0.026 - 0.019 * c(0.04, 2), 0.006 * c(0.30, 2)),
    )
    gait(m, 2, 0.86, 0.60, 0.080, 0.058, [(0.0, -17), (0.10, 0), (0.36, 3), (0.60, 54), (0.72, 48), (0.90, -12)])
    for s, way in (("l", -1), ("r", 1)):
        beat = way * c(0.04)
        late = way * c(0.13)
        m.arm(s, swing=1 + 25 * beat + 3 * slow, out=11 + 3 * c(0.2, 2), elbow=27 + 15 * late, inward=24, palm=20, wrist=12 + 9 * way * c(0.24), shoulder=2.5 * c(0.12, 2))
    loose(m)
    m.look(down=2, left=4 * slow)
    m.blink(1.1)
    m.feel(smile=0.40, brows_up=0.10)
    return hang(m)


def run(body):
    """Flat out, for the joy of it: knees up, elbows out, chin up."""
    m = Motion("run", body, 1.16)
    p = m.phase * 2
    c = lambda shift, times=1: np.cos(TAU * times * (p - shift))
    m.carriage(
        pelvis=(9 + 2 * c(0.1, 2), -12 * c(0.0), -5 * c(0.16)),
        chest=(9 + 3 * c(0.12, 2), 13 * c(0.03), 5 * c(0.20)),
        head=(1 + 3 * c(0.20, 2), 3 * c(0.10), 3 * c(0.3)),
        shift=(0.008 * c(0.2), -0.040 - 0.030 * c(0.17, 2), 0),
    )
    gait(m, 2, 1.52, 0.34, 0.060, 0.17, [(0.0, -6), (0.08, 0), (0.18, 4), (0.36, 58), (0.52, 80), (0.72, 26), (0.92, -8)], toe_out=4, ahead=-0.04)
    for s, way in (("l", -1), ("r", 1)):
        beat = way * c(0.02)
        m.arm(s, swing=-6 + 46 * beat, out=22 + 4 * c(0.2, 2), elbow=84 + 16 * beat, inward=16 + 18 * beat, palm=14, wrist=8 * way * c(0.2), shoulder=6)
    loose(m, 14)
    m.look(down=-1)
    m.feel(grin=0.85, jaw_open=0.12, brows_up=0.15)
    return hang(m)


def tiptoe(body):
    """Up on his toes, knees high, arms out, holding his breath."""
    m = Motion("tiptoe", body, 2.6)
    p = m.phase
    c = lambda shift, times=1: np.cos(TAU * times * (p - shift))
    glance = curve(p, (0.0, 0), (0.25, 16), (0.5, 0), (0.75, -16))
    m.carriage(
        pelvis=(12, -6 * c(0.0), -5 * c(0.33)),
        chest=(21 + 2 * c(0.05, 2), 5 * c(0.05), 6 * c(0.33)),
        head=(4 + 3 * c(0.1, 2), glance, 4 * c(0.40)),
        shift=(0.026 * c(0.33), -0.046 - 0.016 * c(0.08, 2), -0.010 + 0.012 * c(0.2, 2)),
    )
    gait(m, 1, 0.52, 0.66, 0.075, 0.13, [(0.0, 0), (0.12, 2), (0.50, 2), (0.68, 16), (0.82, 2), (0.94, -4)], toe_out=5, knee_out=0.22, tip=40, ahead=0.0)
    for s, way in (("l", -1), ("r", 1)):
        beat = way * c(0.05)
        m.arm(s, swing=16 + 11 * beat, out=42 + 7 * way * c(0.33), elbow=78 + 8 * beat, inward=-18, palm=96, wrist=-24, shoulder=13)
        m.curl(s, thumb=-6, index=-4, middle=2, ring=5, pinky=0)
    m.look(down=9, left=glance * 0.5)
    m.blink(1.55)
    m.feel(brows_up=0.42, say_pp=0.45, worry=0.12)
    return hang(m)


def carry(body):
    """Small smooth steps, both hands cupped at the chest, eyes on what they hold."""
    m = Motion("carry", body, 2.1)
    p = m.phase * 2
    c = lambda shift, times=1: np.cos(TAU * times * (p - shift))
    check = ease((np.cos(TAU * (m.phase - 0.78)) - 0.55) / 0.35)  # a quick look at the way ahead
    m.carriage(
        pelvis=(4, -5 * c(0.02), -3.5 * c(0.20)),
        chest=(6 + 1 * c(0.16, 2), 2.5 * c(0.05), 2.0 * c(0.24)),
        head=(25 - 19 * check, 2 * c(0.1), 2.0 * c(0.3)),
        shift=(0.012 * c(0.28), -0.034 - 0.007 * c(0.04, 2), 0),
    )
    gait(m, 2, 0.62, 0.66, 0.085, 0.040, [(0.0, -8), (0.10, 0), (0.44, 2), (0.66, 34), (0.78, 26), (0.94, -5)])
    cup(m)
    m.look(down=16 - 12 * check)
    m.blink(0.55)
    m.feel(brows_up=0.18, say_pp=0.25, smile=0.12)
    return hang(m)


def cup(m, height=0.0, ahead=0.0):
    """Brings both hands together in front of the chest, palms up, little fingers touching."""
    for s in "lr":
        m.arm(s, 20, 10, 90, inward=50)
    for s, way in (("l", 1), ("r", -1)):
        chest = m.at("spine_03")
        goal = chest + np.einsum("fij,j->fi", m.chest, [way * 0.050, height, 0.160 + ahead])
        elbow = np.einsum("fij,j->fi", m.chest, [way * 0.75, -1.0, -0.35])
        # Hands point ahead and in, palms to the sky and tipped towards each other.
        frame = clips.hand(s, along=(-way * 0.20, 0.10, 1.0), palm=(-way * 0.42, 0.92, 0.0))
        m.reach(f"upperarm_{s}", f"lowerarm_{s}", f"hand_{s}", goal, elbow, hold=m.chest @ frame)
        m.curl(s, thumb=6, index=17, middle=20, ring=22, pinky=24)


def idle(body):
    """Never still: he slouches on one leg, scratches a calf with the other foot, looks about and counts."""
    m = Motion("idle", body, 10.0)
    c = lambda shift, times=1: np.cos(TAU * times * (m.phase - shift))
    lean = curve(m.phase, (0.0, 1), (0.42, 1), (0.51, -1), (0.90, -1), (0.99, 1))  # which leg he stands on
    turned = lambda early: curve(m.phase + early, (0.0, 6), (0.08, 24), (0.20, 20), (0.30, -6), (0.46, -10), (0.60, -30), (0.74, -28), (0.86, 0))
    look = turned(0)
    tilt = curve(m.phase, (0.0, 5), (0.10, 9), (0.26, 3), (0.44, -8), (0.60, 3), (0.80, 8))
    down = curve(m.phase, (0.0, 2), (0.10, -5), (0.22, 6), (0.34, 4), (0.46, 16), (0.58, 14), (0.68, -5), (0.90, 2))
    breath = c(0.1, 4)
    itch = curve(m.phase, (0.10, 0), (0.15, 1), (0.31, 1), (0.36, 0))  # his right foot is up behind his left calf
    m.carriage(
        pelvis=(6, look * 0.10 - 5 * lean, -9.0 * lean),
        chest=(-3 + 0.8 * breath + down * 0.2 + 3 * itch, look * 0.36 + 3 * lean, 7.0 * lean + 3 * itch),
        head=(down, look, tilt + 1.5 * lean),
        shift=(0.050 * lean + 0.006 * itch, -0.016 + 0.0015 * breath, 0.010 + 0.004 * c(0.3, 2)),
    )
    free_r, free_l = np.clip(lean, 0, 1), np.clip(-lean, 0, 1)
    ankle = {s: body.position[clips.INDEX[f"foot_{s}"]] for s in "lr"}
    hips = body.position[clips.INDEX["pelvis"], 2]
    rub = np.cos(TAU * m.phase * m.seconds * 1.9)
    twist = np.cos(TAU * m.phase * m.seconds * 0.6)
    flat = lambda s, way: np.array([way * 0.058, ankle[s][2] + 0.015 * way])
    miss = 0
    # Right: rests on its curled toes, then goes up to scratch, then rests again.
    rest_r, up_r = flat("r", -1) + (free_r[:, None] * (0.016, -0.045)), np.array([0.036, hips - 0.075])
    ground = rest_r + (up_r - rest_r) * itch[:, None]
    heel = free_r * (38 + 5 * twist) * (1 - itch) + 62 * itch
    knee = np.stack([-0.12 + 0.26 * free_r - 0.10 * itch, np.zeros(m.frames), np.ones(m.frames)], 1)
    miss = max(miss, m.tread("r", ground, heel, -9 + free_r * 16 + 14 * itch, knee, itch * (0.105 + 0.022 * rub), heel * (1 - 0.75 * itch)))
    # Left: draws in the dust with its toes.
    draw = np.stack([0.014 + 0.014 * twist, 0.050 + 0.014 * np.sin(TAU * m.phase * m.seconds * 0.6)], 1)
    ground = flat("l", 1) + free_l[:, None] * draw
    knee = np.stack([0.12 - 0.10 * free_l, np.zeros(m.frames), np.ones(m.frames)], 1)
    miss = max(miss, m.tread("l", ground, free_l * 24, 9 + free_l * (8 + 8 * twist), knee))
    print(f"idle: feet miss by at most {miss * 1000:.1f} mm")
    # The left hand fiddles with the knot of the wrap.
    m.arm("l", swing=10, out=30, elbow=70, inward=40)
    turned_hips = m.world()[0][:, clips.INDEX["pelvis"]] @ body.rotation[clips.INDEX["pelvis"]].T
    tug = np.clip(np.cos(TAU * m.phase * m.seconds * 0.5), 0, 1) ** 2
    goal = np.array([0.150, 0.088, 0.112]) + np.stack([0.004 * tug, 0.010 * tug, 0.010 * tug], 1)
    goal = m.at("pelvis") + np.einsum("fij,fj->fi", turned_hips, goal)
    frame = clips.hand("l", along=(-0.72, -0.50, 0.34), palm=(-0.45, 0.10, -0.85))
    m.reach("upperarm_l", "lowerarm_l", "hand_l", goal, (0.9, -0.3, -0.55), hold=turned_hips @ frame)
    m.curl("l", thumb=12 + 4 * tug, index=24 + 8 * tug, middle=30 + 8 * tug, ring=34, pinky=36)
    count = ease((m.phase - 0.42) / 0.07) * (1 - ease((m.phase - 0.64) / 0.08))  # the counting hand comes up
    m.arm("r", swing=-4 + 4 * twist * (1 - count) + 22 * count, out=13 + 3 * itch, elbow=24 + 68 * count + 10 * itch, inward=26 + 12 * count,
          palm=34 - 94 * count, wrist=10 + 8 * count, shoulder=2 + 1.5 * breath)
    tap = lambda k: ease((m.phase - 0.47 - 0.028 * k) / 0.020) * count  # one finger after another
    m.curl("r", thumb=4 + 18 * tap(4), index=10 - 10 * count + 52 * tap(0), middle=16 - 15 * count + 54 * tap(1),
           ring=20 - 18 * count + 54 * tap(2), pinky=22 - 19 * count + 52 * tap(3))
    m.look(down=0.35 * down, left=0.8 * (turned(0.012) - look))
    m.blink(0.75, 2.9, 3.15, 5.6, 8.3)
    say = lambda k: np.clip(1 - np.abs(m.phase - 0.485 - 0.028 * k) / 0.017, 0, 1) * 0.55
    m.feel(brows_up=0.35 * curve(m.phase, (0.0, 0), (0.10, 1), (0.28, 0), (0.68, 0.7), (0.82, 0)),
           smile=0.25, grin=0.60 * curve(m.phase, (0.0, 0), (0.64, 0), (0.74, 1), (0.88, 1), (0.97, 0)),
           say_aa=say(0) * 0.6, say_ch=say(1), say_i=say(2), say_o=say(3), say_e=say(4) * 0.8)
    return hang(m)


def crouched(m, down):
    """A child's squat: heels flat, knees wide, forearms resting on them. `down` runs 0 to 1."""
    down = np.broadcast_to(down, m.frames)
    c = lambda shift, times=1: np.cos(TAU * times * (m.phase - shift))
    look = 10 * c(0.2) * down if m.loop else 0 * down
    tilt = 8 * c(0.45) * down if m.loop else 5 * down
    sway = c(0.1, 2) * down if m.loop else 0 * down
    body = m.body
    hips = body.position[clips.INDEX["thigh_l"], 1]
    m.carriage(
        pelvis=(2 + 26 * down, 0, 0.8 * sway),
        chest=(-1 + 36 * down + 0.8 * sway, look * 0.3, 1.5 * sway),
        head=(2 + 16 * down + 2 * sway, look, tilt),
        shift=(0.006 * sway, -(hips - 0.200) * down - 0.012, -0.125 * down),
    )
    miss = 0
    for s, way in (("l", 1), ("r", -1)):
        ankle = body.position[clips.INDEX[f"foot_{s}"]]
        ground = np.tile([way * 0.075, ankle[2] + 0.02 * way], (m.frames, 1))
        knee = np.stack([way * (0.10 + 0.12 * down), 0.25 * down, np.ones(m.frames)], 1)
        miss = max(miss, m.tread(s, ground, 0, way * (9 + 5 * down), knee))
    print(f"{m.name}: feet miss by at most {miss * 1000:.1f} mm")
    return down, look, sway


def crouch(body):
    """Down on his haunches, looking hard at something small."""
    m = Motion("crouch", body, 4.0)
    _, look, sway = crouched(m, 1.0)
    poke = 0.5 + 0.5 * np.cos(TAU * (m.phase - 0.55))
    rest_on_knee(m, "l", goal=(-0.03, 0.055, 0.085), along=(-0.65, -0.45, 0.6), palm=(-0.1, -0.8, -0.5))
    # The other reaches down to touch whatever he has found.
    m.arm("r", 50, 14, 30, inward=30)
    goal = np.stack([np.full(m.frames, -0.150), 0.150 - 0.035 * poke, np.full(m.frames, 0.255)], 1) + m.at("root")
    m.reach("upperarm_r", "lowerarm_r", "hand_r", goal, (-0.6, 0.1, -0.5), hold=np.tile(clips.hand("r", (0.12, -0.85, 0.5), (0.35, -0.4, -0.8)), (m.frames, 1, 1)))
    m.curl("l", thumb=4, index=10, middle=15, ring=19, pinky=21)
    m.curl("r", thumb=14, index=2, middle=36, ring=42, pinky=44)
    m.look(down=14, left=0.3 * look)
    m.blink(1.0, 3.1)
    m.feel(brows_up=0.30 + 0.2 * poke, smile=0.10, say_o=0.12)
    return hang(m, give=1.6, tuck=0.3)  # wide knees open the overlap, and he tucks the front down


def rest_on_knee(m, side, goal, along, palm):
    """Lays a forearm over its own knee: `goal` is where the wrist goes, seen from the knee."""
    way = 1 if side == "l" else -1
    mirror = np.array([way, 1, 1])
    m.arm(side, 50, 20, 40, inward=40)
    wrist = m.at(f"calf_{side}") + np.array(goal) * mirror
    frame = clips.hand(side, np.array(along) * mirror, np.array(palm) * mirror)
    m.reach(f"upperarm_{side}", f"lowerarm_{side}", f"hand_{side}", wrist, np.array([0.9, -0.35, -0.3]) * mirror, hold=np.tile(frame, (m.frames, 1, 1)))


def faces(body):
    """Every face shape in turn, one a second in the order of `face.SHAPES`, to look at them."""
    m = Motion("faces", body, len(face.SHAPES), loop=False, rate=1)
    m.carriage((2, 0, 0), (-1, 0, 0), (2, 0, 0))
    for s in "lr":
        m.arm(s, swing=2, out=11, elbow=17, inward=30, palm=28)
    loose(m)
    for k, name in enumerate(face.SHAPES):
        m.feel(**{name: np.arange(m.frames) == k})
    return m


MOVES = {f.__name__: f for f in (idle, walk, tiptoe, run, crouch, carry, faces)}


def moves(body):
    return [make(body) for make in MOVES.values()]
