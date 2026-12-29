"""How a wrap hangs, clings and swings: a small cloth, solved over the legs of a clip.

The cloth is a tube of particles pinned round the waist. It cannot stretch, it
may fold, and it stays outside his thighs, shins, seat and belly. After each
clip is solved, two bones for every strip are laid along it. The game plays
those bones, so nothing is simulated while it runs.

Metres, Y up, +Z ahead, one second of cloth for one second of clip.
"""

import numpy as np

import skeleton
from kit import smoothstep
from skeleton import INDEX, NAMES, unit

FINE = 4  # columns of particles for each strip
COLUMNS = FINE * len(skeleton.CLOTH)
ROWS = 9  # and down it; the middle one is where the two bones of a strip meet
STEPS, PASSES = 6, 4  # steps in a frame, and times the cloth is pulled into shape in each
AIR, REST = 0.7, 1.2  # how fast air takes the cloth's speed, and how fast the cloth loses its own, per second
GRIP = 0.35  # how much of a slide over the skin is stopped at each step
CLOTH = 0.007  # how far the cloth keeps from the skin
LEGS = slice(0, 4)  # which of `limbs` are legs


def ring(body):
    """The cloth as he stands: down from the waist, and out over his seat. (columns, rows, 3)"""
    waist = body.position[[INDEX[f"cloth_{name}_01"] for name in skeleton.CLOTH]]
    share = (np.arange(FINE) / FINE)[None, :, None]
    waist = (waist[:, None] * (1 - share) + np.roll(waist, -1, 0)[:, None] * share).reshape(COLUMNS, 3)
    middle = waist.mean(0)
    # Straight lines between the strips would cut the corners off a round waist.
    far = np.linalg.norm(waist - middle, axis=1)
    round_ = np.interp(np.arange(COLUMNS), np.arange(0, COLUMNS + 1, FINE), np.append(far[::FINE], far[0]))
    waist = middle + (waist - middle) * (round_ / far)[:, None]
    cloth = waist[:, None] - np.linspace(0, body.drop, ROWS)[None, :, None] * np.array([0, 1.0, 0])
    a, b, ra, rb = limbs(body, body.rotation[None], body.position[None])
    for _ in range(30):
        below = cloth[:, 1:].reshape(-1, 3)
        q, t = nearest(below, a[0], b[0])
        away = (below[:, None] - q) * (1, 0, 1)
        far = np.linalg.norm(below[:, None] - q, axis=-1)
        deep = np.maximum(ra + (rb - ra) * t + CLOTH - far, 0)
        push = unit(away) * deep[..., None]
        cloth[:, 1:] += push[np.arange(len(below)), deep.argmax(1)].reshape(COLUMNS, ROWS - 1, 3)
    return cloth


def limbs(body, rotation, position):
    """What the cloth lies on: capsules as (ends A, ends B, radius at A, radius at B) for every frame."""
    size = body.position[INDEX["thigh_l"], 1] / 0.62  # against the first body this was fitted on
    hips = body.position[INDEX["pelvis"]]

    def fixed(bone, point):
        i = INDEX[bone]
        return position[:, i] + (rotation[:, i] @ body.rotation[i].T) @ (np.asarray(point) - body.position[i])

    out = []
    for s in "lr":  # the legs come first
        hip, knee, ankle = (position[:, INDEX[f"{b}_{s}"]] for b in ("thigh", "calf", "foot"))
        out.append((hip, knee, 0.050 * size, 0.050 * size))
        out.append((knee, ankle, 0.050 * size, 0.036 * size))
    for way in (1, -1):
        seat = hips + np.array([way * 0.045, -0.030, -0.032]) * size
        out.append((fixed("pelvis", seat), fixed("pelvis", seat + (0, 0.03 * size, 0)), 0.056 * size, 0.056 * size))
        belly = hips + np.array([way * 0.032, 0.040, 0.030]) * size
        out.append((fixed("pelvis", belly), fixed("spine_02", belly + (0, 0.17 * size, 0)), 0.076 * size, 0.080 * size))
    a, b, ra, rb = zip(*out)
    return np.stack(a, 1), np.stack(b, 1), np.array(ra), np.array(rb)


def nearest(points, a, b):
    """The closest point on each limb's axis to each particle, and how far along it."""
    axis = b - a
    t = np.clip(((points[:, None] - a) * axis).sum(-1) / (axis * axis).sum(-1), 0, 1)
    return a + t[..., None] * axis, t


def threads(rest, give):
    """What holds the cloth together, in batches that share no particle: (i, j, shortest, longest, strength).

    `give` is how many times wider the hem may get as the overlap of the wrap opens.
    """
    index = np.arange(COLUMNS * ROWS).reshape(COLUMNS, ROWS)
    flat = rest.reshape(-1, 3)
    out = []

    def tie(i, j, low, high, strength):
        i, j = i.ravel(), j.ravel()
        length = np.linalg.norm(flat[i] - flat[j], axis=1)
        out.append((i, j, low * length, high * length, strength))

    wide = 1.04 + (give - 1) * smoothstep(0, 0.5, np.linspace(0, 1, ROWS))
    across, down = np.linalg.norm(rest[0] - rest[1], axis=1), np.linalg.norm(rest[0, 1] - rest[0, 0])
    slant = np.sqrt((wide[1:] * across[1:]) ** 2 + down**2) / np.sqrt(across[1:] ** 2 + down**2) + 0.03
    both = lambda values, of: np.broadcast_to(values, of.shape).ravel()
    right = np.roll(index, -1, 0)
    for odd in (0, 1):
        tie(index[:, odd:-1:2], index[:, odd + 1 :: 2], 0.97, 1.0, 1.0)  # down the cloth
        tie(index[odd::2], right[odd::2], 0.45, both(wide, index[odd::2]), 1.0)  # round it: it may gather
        most = both(slant[odd::2], index[:, odd + 1 :: 2])
        tie(index[:, odd:-1:2], right[:, odd + 1 :: 2], 0.75, most, 0.7)  # and it resists skewing
        tie(right[:, odd:-1:2], index[:, odd + 1 :: 2], 0.75, most, 0.7)
    for start in (0, 1, 2, 3):  # a fold is round, not sharp
        tie(index[:, start:-2:4], index[:, start + 2 :: 4], 0.80, 9.0, 0.35)
        if start < 2:
            pair = np.arange(COLUMNS).reshape(-1, 4)[:, [start, start + 2]]
            tie(index[pair[:, 0]], index[pair[:, 1]], 0.62, 9.0, 0.25)
    return out


def solve(motion, give=1.0, tuck=0.0):
    """Particle positions for every frame of a clip: (frames, columns, rows, 3).

    `tuck`, 0 to 1, is how firmly the front of the hem is held down between his shins.
    """
    body, rate = motion.body, 1 / (motion.times[1] - motion.times[0])
    rotation, position = motion.world()
    rest = ring(body)
    hips = INDEX["pelvis"]
    turned = rotation[:, hips] @ body.rotation[hips].T
    waist = position[:, None, hips] + np.einsum("fij,cj->fci", turned, rest[:, 0] - body.position[hips])
    a, b, ra, rb = limbs(body, rotation, position)
    a0, b0, _, _ = limbs(body, body.rotation[None], body.position[None])
    flat = rest.reshape(-1, 3)

    # Start from standing, move into the first frame, then play a loop until it repeats.
    lead = round(rate * 0.8)
    s = np.linspace(0, 1, lead, endpoint=False)
    s = (s * s * (3 - 2 * s))
    into = lambda first, track: np.concatenate([first + (track[0] - first) * s.reshape(-1, *[1] * first.ndim), np.repeat(track[:1], lead // 2, 0)])
    count = motion.frames - 1 if motion.loop else motion.frames
    # A loop is entered a second and a half before its start.
    early = np.arange(-round(1.5 * rate), count + 1) % count if motion.loop else np.arange(count)
    path = lambda first, track: np.concatenate([into(first, track[early]), track[early]])
    waist, a, b = path(rest[:, 0], waist), path(a0[0], a), path(b0[0], b)

    def pushed(p, a, b, side, ra=ra, rb=rb):
        """How far each particle must go to be clear of every limb. Also what was measured on the way."""
        q, t = nearest(p, a, b)
        away = p[:, None] - q
        # Cloth caught by a quick knee goes back to the side it came from, never through.
        away = away - 2 * np.minimum((away * side).sum(-1), 0)[..., None] * side
        far = np.linalg.norm(away, axis=-1)
        deep = np.maximum(ra + (rb - ra) * t + CLOTH - far, 0)
        goal = q + away * (1 + deep / np.maximum(far, 1e-6))[..., None]
        touching = (deep > 0)[..., None]
        return ((goal - p[:, None]) * touching).sum(1) / np.maximum(touching.sum(1), 1), away, far, deep, t

    ties = threads(rest, give)
    pinned = np.zeros((COLUMNS, ROWS), dtype=bool)
    pinned[:, 0] = True
    weight = (~pinned.ravel()).astype(float)
    ties = [(i, j, low, high, strength, weight[i, None], weight[j, None], np.maximum(weight[i] + weight[j], 1e-9)) for i, j, low, high, strength in ties]
    top = np.flatnonzero(pinned)
    front = (np.arange(-FINE + 1, FINE) % COLUMNS) * ROWS + ROWS - 1
    beside = (flat[front] - flat[ROWS - 1]) * (0.6, 0, 0)
    wind = np.array([0, 0, -motion.speed])
    step = 1 / rate / STEPS
    p, speed = flat.copy(), np.zeros_like(flat)
    kept = [p.reshape(rest.shape)]
    side = unit(p[:, None] - nearest(p, a[0], b[0])[0])  # from each limb towards each particle
    was = unit(b[0] - a[0])
    for f in range(1, len(waist)):
        for k in range(1, STEPS + 1):
            share = k / STEPS
            now_a, now_b = a[f - 1] + (a[f] - a[f - 1]) * share, b[f - 1] + (b[f] - b[f - 1]) * share
            moved_a, moved_b = (a[f] - a[f - 1]) / STEPS, (b[f] - b[f - 1]) / STEPS
            speed[:, 1] -= 9.81 * step
            speed += (wind - speed) * (1 - np.exp(-AIR * step))
            before = p
            p = p + speed * step
            # A limb takes the side the cloth lies on round with it.
            axis = unit(now_b - now_a)
            spin = np.cross(was, axis)
            side = side + np.cross(spin, side) + np.cross(spin, np.cross(spin, side)) / (1 + (was * axis).sum(1, keepdims=True))
            was = axis
            # The band goes with the hips, but a raised thigh pushes it up into the crease.
            band = waist[f - 1] + (waist[f] - waist[f - 1]) * share
            for _ in range(3):
                band = band + pushed(band, now_a[LEGS], now_b[LEGS], side[top][:, LEGS], ra[LEGS], rb[LEGS])[0]
            between = (now_b[1] + now_b[3]) / 2
            for turn_ in range(PASSES):
                p[top] = band
                p[front] += tuck * min(f / lead, 1) * (between + beside - p[front])
                for i, j, low, high, strength, wi, wj, both in ties:
                    d = p[j] - p[i]
                    far = np.sqrt((d * d).sum(1))
                    fix = (strength * (far - np.clip(far, low, high)) / np.maximum(far, 1e-9) / both)[:, None] * d
                    p[i] += wi * fix
                    p[j] -= wj * fix
                push, away, far, deep, t = pushed(p, now_a, now_b, side)
                push[top] = 0
                p += push
                if deep.any():
                    if turn_ == PASSES - 1:  # skin drags the cloth along with it
                        limb = deep.argmax(1)
                        row = np.flatnonzero(deep.max(1) > 0)
                        limb = limb[row]
                        out = away[row, limb] / np.maximum(far[row, limb], 1e-6)[:, None]
                        slide = p[row] - before[row] - moved_a[limb] - (moved_b - moved_a)[limb] * t[row, limb][:, None]
                        p[row] -= GRIP * (slide - (slide * out).sum(1, keepdims=True) * out)
                p[:, 1] = np.maximum(p[:, 1], CLOTH)
            clear = far > 0.8 * (ra + (rb - ra) * t)
            side = np.where(clear[..., None], away / np.maximum(far, 1e-6)[..., None], side)
            speed = (p - before) / step * np.exp(-REST * step)
        kept.append(p.reshape(rest.shape))
    if not motion.loop:
        return np.array(kept[-count:])
    last = np.array(kept[-count - 1 :])
    # Close what little gap is left between the end and the start.
    fade = np.linspace(0, 1, count + 1)[:, None, None, None]
    return last + (last[0] - last[-1]) * fade


def weights(around, down):
    """Bone weights for points on a wrap: `around` in strips from the front, `down` from waist (0) to hem (1)."""
    count = len(skeleton.CLOTH)
    first = np.floor(around).astype(int)
    next_ = smoothstep(0, 1, around - first)
    lower = smoothstep(0.36, 0.64, down)
    out = np.zeros((len(around), count, 2))
    row = np.arange(len(around))
    for strip, part in ((first % count, 1 - next_), ((first + 1) % count, next_)):
        out[row, strip, 0] += part * (1 - lower)
        out[row, strip, 1] += part * lower
    return out


def hang(motion, give=1.0, tuck=0.0):
    """Solves the wrap for a clip and lays its bones along the cloth. `give`: see `threads`, `tuck`: see `solve`."""
    body, cloth = motion.body, solve(motion, give, tuck)
    middle = (ROWS - 1) // 2
    count, frames = len(skeleton.CLOTH), len(cloth)
    turned = np.empty((frames, count, 2, 3, 3))
    for k in range(count):
        column = FINE * k
        beside = cloth[:, (column + 1) % COLUMNS] - cloth[:, column - 1]
        for part, rows in enumerate((slice(0, middle + 1), slice(middle, ROWS))):
            line = cloth[:, column, rows]
            along = unit(line[:, -1] - line[:, 0])
            across = -beside[:, rows].mean(1)
            across = unit(across - (across * along).sum(1, keepdims=True) * along)
            turned[:, k, part] = np.stack([across, along, np.cross(across, along)], 2)
    # Now slide the bones so that the skinned cloth lies on the solved one, as nearly as sixteen bones can.
    bones = np.array([[INDEX[f"cloth_{name}_{part}"] for part in ("01", "02")] for name in skeleton.CLOTH])
    held = np.einsum("pqji,npqj->npqi", body.rotation[bones], ring(body).reshape(-1, 1, 1, 3) - body.position[bones])
    around, down = np.meshgrid(np.arange(COLUMNS) / FINE, np.linspace(0, 1, ROWS), indexing="ij")
    amount = weights(around.ravel(), down.ravel())
    matter = (down.ravel() > 0.2)[:, None]  # the waistband goes with the hips
    fit = np.linalg.pinv(amount.reshape(-1, 2 * count) * matter)
    out = unit(np.cross(np.gradient(cloth, axis=2), np.roll(cloth, -1, 1) - np.roll(cloth, 1, 1))).reshape(frames, -1, 3)
    solid = cloth.reshape(frames, -1, 3)
    swung = np.einsum("npq,fpqij,npqj->fni", amount, turned, held)
    goal = solid
    for _ in range(12):
        at = np.einsum("bn,fni->fbi", fit, (goal - swung) * matter).reshape(frames, count, 2, 3)
        skinned = swung + np.einsum("npq,fpqi->fni", amount, at)
        # Where the cloth would sink into him, a knee between two strips say, ask for more.
        goal = goal + np.maximum(((solid - skinned) * out).sum(2), 0)[..., None] * out
    for k in range(count):
        for part in (0, 1):
            motion.aim(NAMES[bones[k, part]], turned[:, k, part])
            motion.place(NAMES[bones[k, part]], at[:, k, part])
    return motion
