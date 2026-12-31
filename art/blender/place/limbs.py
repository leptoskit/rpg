"""One skin over a branching skeleton, with the bark running from trunk into limb.

A fork shares out the ring of vertices below it: a limb takes the arc on its own side, and
both sides meet along a new line over the crotch. Bark therefore flows up the trunk and out
along the limb without a seam. The only break in the grain is that line over the crotch,
which is where a real tree has its branch bark ridge.

The bark sheet is cut into STRIPS upright strips whose edges all match (see bark.py). A limb
can go round on any whole number of them, so the plates keep their size as the wood thins.

Sharing out the ring at a fork is an idea from Jari Komppa's proctree (none of its code is
here): https://github.com/jarikomppa/proctree
"""

import math
from dataclasses import dataclass, field
from itertools import groupby

import numpy as np

from .geometry import mesh

STRIPS = 4
TILE = 2.15  # Metres of bark across the whole sheet, and up it.
STRIP = TILE / STRIPS
FINEST = 2.3  # Thin wood wears finer bark, up to this many times.
COLLAR = 0.55  # How far the swelling starts under a limb, in the limb's radii.


def normal(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v, axis=-1, keepdims=True).clip(1e-9)


@dataclass
class Branch:
    """A centre line, the wood's radius along it, and what grows from it."""

    path: np.ndarray
    radius: np.ndarray
    kids: list["Side"] = field(default_factory=list)
    end: str = "tip"  # tip, broken or scar
    tint: tuple = (1, 1, 1)
    even: bool = False  # Only its bends shape it, as with a root, so rings thin out where it runs straight.

    def __post_init__(self):
        self.path = np.asarray(self.path, float)
        self.radius = np.broadcast_to(np.asarray(self.radius, float), len(self.path)).copy()
        self.along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(self.path, axis=0), axis=1))]

    @property
    def length(self):
        return self.along[-1]

    def at(self, s):
        return np.array([np.interp(s, self.along, self.path[:, k]) for k in range(3)])

    def width(self, s):
        return float(np.interp(s, self.along, self.radius))

    def direction(self, s, reach=None):
        reach = reach or max(0.02, self.width(s))
        return normal(self.at(min(self.length, s + reach)) - self.at(max(0, s - reach)))


@dataclass
class Side:
    """A branch that leaves another, `at` metres along it."""

    at: float
    branch: Branch


@dataclass
class Ring:
    """One turn of the skin. The grain may jump by whole strips between two edges."""

    ids: np.ndarray  # n vertices, anticlockwise about the direction of growth
    u: np.ndarray  # n edges x 2 ends, in strips
    v: np.ndarray  # n vertices, in sheets


@dataclass
class Detail:
    """What one level of detail may spend."""

    row: float = 2.3  # Ring spacing, in radii.
    least: float = 0.10  # and in metres
    blend: int = 4  # Rows between a fork and the first plain ring.
    crotch: int = 6  # Edges over the widest crotch.
    thinnest: int = 5  # A limb never has fewer sides.
    facet: float = 0.055  # Width of a face on thick wood, in metres.

    def sides(self, radius):
        return max(self.thinnest, math.ceil(math.tau * radius / (self.facet * min(1, 0.35 + radius / 0.12))))


class Skin:
    def __init__(self, detail, lumps=None):
        self.detail, self.lumps = detail, lumps
        self.flow = 1  # -1 while growing roots, so the sheet runs on through the waist of the tree.
        self.p, self.c, self.f, self.uv = [], [], [], []

    # --- vertices and faces

    def ring(self, points, tint, u, v):
        first = len(self.p)
        self.p.extend(np.asarray(points, float))
        self.c.extend(np.broadcast_to(tint, (len(points), 3)))
        return Ring(np.arange(first, len(self.p)), np.asarray(u, float), np.asarray(v, float))

    def bridge(self, a, b):
        n = len(a.ids)
        for e in range(n):
            g = (e + 1) % n
            i, j, k, l = a.ids[e], a.ids[g], b.ids[g], b.ids[e]
            t = [(a.u[e, 0], a.v[e]), (a.u[e, 1], a.v[g]), (b.u[e, 1], b.v[g]), (b.u[e, 0], b.v[e])]
            # Split along the shorter diagonal, so a bend does not fold.
            p = [self.p[q] for q in (i, j, k, l)]
            if np.linalg.norm(p[0] - p[2]) <= np.linalg.norm(p[1] - p[3]):
                self.tri((i, j, k), (t[0], t[1], t[2]))
                self.tri((i, k, l), (t[0], t[2], t[3]))
            else:
                self.tri((i, j, l), (t[0], t[1], t[3]))
                self.tri((j, k, l), (t[1], t[2], t[3]))

    def tri(self, ids, uv):
        if len(set(ids)) == 3:
            self.f.append(ids)
            self.uv.append([(self.flow * u / STRIPS, self.flow * v) for u, v in uv])

    def close(self, ring, point, tint):
        self.p.append(np.asarray(point, float))
        self.c.append(np.asarray(tint, float))
        tip = len(self.p) - 1
        v = ring.v.mean() + np.linalg.norm(self.p[ring.ids[0]] - point) / TILE
        for e in range(len(ring.ids)):
            g = (e + 1) % len(ring.ids)
            self.tri(
                (ring.ids[e], ring.ids[g], tip),
                ((ring.u[e, 0], ring.v[e]), (ring.u[e, 1], ring.v[g]), (ring.u[e].mean(), v)),
            )

    # --- growing

    def grow(self, branch, ring, s):
        """Skin a branch from `s` on, splitting the ring wherever something grows from it."""
        for at, node in groupby(sorted(branch.kids, key=lambda k: k.at), key=lambda k: k.at):
            node = list(node)
            below = min(self.below(branch, kid) for kid in node)
            if below < s - 1.2 * node[0].branch.width(0):
                raise ValueError(f"A limb at {at:.2f} m starts inside the fork that ends at {s:.2f} m")
            if below <= s + 0.25 * branch.width(s):
                below = s
            ring, s = self.run(branch, ring, s, below)
            ring, s = self.fork(branch, node, ring, s)
        if branch.end == "tip":
            ring, s = self.run(branch, ring, s, branch.length - 0.4 * branch.width(branch.length))
            self.close(ring, branch.path[-1], branch.tint)
        else:
            ring, s = self.run(branch, ring, s, branch.length)
            self.stop(branch, ring)

    def grow_roots(self, branch, ring, s=0):
        """Grow from the same ring the other way. A root leaves its trunk as a limb does."""
        turned = Ring(ring.ids[::-1], -np.roll(ring.u[::-1, ::-1], -1, 0), -ring.v[::-1])
        self.flow = -1
        self.grow(branch, turned, s)
        self.flow = 1

    @staticmethod
    def frame(points, centre, axis):
        """Angles of a ring's vertices about an axis, unwrapped anticlockwise from the first."""
        out = points - centre
        out = out - (out @ axis)[:, None] * axis
        first = normal(out[0])
        side = np.cross(axis, first)
        angle = np.arctan2(out @ side, out @ first)
        angle = np.where(angle < -1e-6, angle + math.tau, angle)
        # A saddle can fold a vertex back over its neighbour. Keep the order.
        for i in range(1, len(angle)):
            angle[i] = max(angle[i], angle[i - 1] + 0.05)
        if angle[-1] > math.tau - 0.05:
            angle *= (math.tau - 0.05) / angle[-1]
        return first, side, angle

    def plain(self, branch, s, first, side, angle):
        centre, r = branch.at(s), branch.width(s)
        way = np.cos(angle)[:, None] * first + np.sin(angle)[:, None] * side
        p = centre + way * r
        if self.lumps:
            p = p + way * (self.lumps(p) * r)[:, None]
        return p

    def run(self, branch, ring, start, stop):
        """Plain rings, easing from the fork's uneven columns to even ones."""
        if stop <= start + 1e-6:
            return ring, start
        s = start
        while s < stop - 1e-6:
            r = branch.width(s)
            step = max(self.detail.least, self.detail.row * r)
            if branch.even:
                step = self.stride(branch, s, step)
            left = stop - s
            step = left if left < 1.45 * step else step
            s += step
            axis = branch.direction(s)
            first, side, angle = self.frame(np.array([self.p[i] for i in ring.ids]), branch.at(s - step), axis)
            even = np.arange(len(angle)) * math.tau / len(angle)
            even += (angle - even).mean()
            pull = 1 - math.exp(-step / (3.5 * r))
            angle = angle + (even - angle) * pull
            rate = np.clip(self.strips(ring) * STRIP / (math.tau * r), 0.75, FINEST)
            u = self.relax(ring.u, pull)
            v = ring.v + (ring.v.mean() - ring.v) * pull + step * rate / TILE
            drop = None
            if len(angle) > self.detail.sides(branch.width(s)):
                drop = self.spare(u, angle)
            if drop is None:
                p = self.plain(branch, s, first, side, angle)
                new = self.ring(p, branch.tint, u, v)
                self.bridge(ring, new)
            else:
                new = self.narrow(branch, ring, s, first, side, angle, u, v, drop)
            ring = new
        return ring, stop

    @staticmethod
    def stride(branch, s, step):
        """The longest step, up to three, over which the wood turns less than a ring can hide."""
        way = branch.direction(s)
        for longer in (3, 2.4, 1.8, 1.4):
            far = s + longer * step
            if far <= branch.length and all(way @ branch.direction(s + t * longer * step) > 0.978 for t in (0.5, 1)):
                return longer * step
        return step

    @staticmethod
    def spare(u, angle):
        """The narrowest face that can close without crossing a jump in the grain."""
        n = len(u)
        width = np.diff(np.r_[angle, angle[0] + math.tau])
        whole = [abs(u[e, 0] - u[e - 1, 1]) < 1e-6 and abs(u[e, 1] - u[(e + 1) % n, 0]) < 1e-6 for e in range(n)]
        # The first vertex carries the frame, so keep it.
        ids = [e for e in range(1, n - 1) if whole[e]]
        return min(ids, key=lambda e: width[e]) if ids else None

    def narrow(self, branch, ring, s, first, side, angle, u, v, e):
        """Close one face, so a limb loses sides as it thins."""
        n = len(u)
        middle = (u[e, 0] + u[e, 1]) / 2
        u = u.copy()
        u[e - 1, 1] = u[e + 1, 0] = u[e] = middle
        angle, v = angle.copy(), v.copy()
        angle[e] = (angle[e] + angle[e + 1]) / 2
        v[e] = (v[e] + v[e + 1]) / 2
        keep = [i for i in range(n) if i != e + 1]
        p = self.plain(branch, s, first, side, angle[keep])
        new = self.ring(p, branch.tint, u[[i for i in range(n) if i != e]], v[keep])
        ids = np.insert(new.ids, e + 1, new.ids[e])
        self.bridge(ring, Ring(ids, u, v))
        return new

    @staticmethod
    def strips(ring):
        return abs(ring.u[:, 1] - ring.u[:, 0]).sum()

    @staticmethod
    def relax(u, pull):
        """Even out the grain between two jumps. The jumps stay on whole strips."""
        n = len(u)
        jumps = [e for e in range(n) if abs(u[e, 0] - u[e - 1, 1]) > 1e-6]
        out = u.copy()
        for k, a in enumerate(jumps):
            b = jumps[(k + 1) % len(jumps)]
            m = (b - a) % n or n
            ids = [(a + i) % n for i in range(m)]
            flat = np.linspace(u[ids[0], 0], u[ids[-1], 1], m + 1)
            for i, e in enumerate(ids):
                out[e] += (flat[i : i + 2] - u[e]) * pull
        # The two ends of an edge moved separately. Join the neighbours again.
        for e in range(n):
            if e not in jumps:
                out[e, 0] = out[e - 1, 1]
        return out

    # --- forks

    def below(self, branch, kid):
        """Where the parent's last whole ring stands: just under the limb's collar."""
        limb, s = kid.branch, kid.at
        r, w = branch.width(s), limb.width(0)
        d = branch.direction(s)
        away = normal(limb.at(min(limb.length, r + w)) - limb.path[0])
        cos = float(np.clip(d @ away, -0.6, 0.94))
        sin = math.sqrt(1 - cos * cos)
        reach = max(0, r - w * cos) / sin
        return s - w * sin + reach * cos - COLLAR * w

    def fork(self, branch, node, ring, s):
        """Split a ring among everything that grows from one node. Hand back the parent's share."""
        up = branch.direction(min(s, node[0].at))
        low = np.ones(len(ring.ids), bool)  # What still stands on the last whole ring.
        limbs = []
        for kid in node:
            limb = kid.branch
            # A thin limb is measured where it comes through the bark, before it bends away.
            r, w = branch.width(kid.at), limb.width(0)
            ahead = max(min(1.6 * r, r + 1.5 * w), 2.2 * w)
            (limb_ring, limb_low), (ring, low) = self.split(branch, kid, ring, low, branch.at(s), up, ahead)
            axis = normal(limb.at(min(limb.length, ahead)) - branch.at(kid.at))
            limbs.append((limb, *self.settle(limb, limb_ring, 0.0, axis, up, limb_low)))
        ahead = max(1.6 * branch.width(kid.at), 2.2 * max(k.branch.width(0) for k in node))
        axis = normal(branch.at(min(branch.length, kid.at + ahead)) - branch.at(kid.at))
        # A shoot a fifth as thick as its parent hardly dents the ring, so the parent is round again sooner.
        slight = max(k.branch.width(0) for k in node) < 0.2 * branch.width(kid.at)
        rest = self.settle(branch, ring, kid.at, axis, up, low, slight)
        for limb in limbs:
            self.grow(*limb)
        return rest

    def split(self, branch, kid, ring, low, foot, up, ahead):
        """Give a limb its arc of the ring, and close both sides along a new line over the crotch."""
        limb, n = kid.branch, len(ring.ids)
        centre, r, w = branch.at(kid.at), branch.width(kid.at), limb.width(0)
        da = normal(branch.at(min(branch.length, kid.at + ahead)) - centre)
        db = normal(limb.at(min(limb.length, ahead)) - centre)
        points = np.array([self.p[i] for i in ring.ids])
        p, q = self.share(points, foot, up, db - da, w / r)
        arc = (q - p) % n
        if not all(low[(p + i) % n] for i in range(arc + 1)):
            raise ValueError(f"Two limbs at {kid.at:.2f} m want the same side of the trunk")
        over = max(2, 2 * round(self.detail.crotch * min(1, w / 0.16) / 2))
        over = max(over, self.detail.thinnest - arc, self.detail.thinnest - (n - arc))
        ra, rb = branch.width(min(branch.length, kid.at + 0.5 * ahead)), limb.width(0.4 * ahead)
        saddle = centre + self.crotch(da, db, ra, rb, points[q] - points[p], over)
        top = self.ring(saddle, np.multiply(branch.tint, 0.42), np.zeros((len(saddle), 2)), np.zeros(len(saddle)))
        base = ring.v[low].mean()
        for first, count, crown, body, begin in (
            (p, arc, top.ids, limb, 0.0),
            (q, n - arc, top.ids[::-1], branch, kid.at),
        ):
            ids = [(first + i) % n for i in range(count + 1)]
            line = np.array([self.p[i] for i in (ring.ids[ids[-1]], *crown, ring.ids[ids[0]])])
            length = np.linalg.norm(np.diff(line, axis=0), axis=1).sum() / STRIP
            u = self.wrap(ring.u[ids[:-1]], len(crown) + 1, body.width(begin + ahead * 0.5), length)
            v = np.r_[ring.v[ids], np.full(len(crown), base)]
            yield Ring(np.r_[ring.ids[ids], crown], u, v), np.r_[low[ids], np.zeros(len(crown), bool)]

    @staticmethod
    def share(points, centre, up, towards, girth):
        """The first and last vertices of a limb's share of the ring."""
        n = len(points)
        first, side, angle = Skin.frame(points, centre, up)
        towards = normal(towards - (towards @ up) * up)
        facing = math.atan2(towards @ side, towards @ first)
        half = math.asin(min(0.985, 1.18 * girth))
        p, q = (int(np.argmin(abs(np.angle(np.exp(1j * (angle - a)))))) for a in (facing - half, facing + half))
        while (q - p) % n < (2 if n < 8 or girth < 0.35 else 3):
            if (q - p) % n % 2:
                p = (p - 1) % n
            else:
                q = (q + 1) % n
        while (p - q) % n < 3:
            q = (q - 1) % n
        return p, q

    @staticmethod
    def crotch(da, db, ra, rb, towards, edges):
        """The line over the fork, from the far side of the limb round to the near one."""
        across = normal(np.cross(da, db))
        across = across * np.sign(across @ towards)
        turn = np.linspace(0, math.pi, edges + 1)[1:-1]
        out = np.cos(turn)[:, None] * across + np.sin(turn)[:, None] * normal(da - (da @ db) * db)

        def flat(x):
            return x - (x @ da)[..., None] * da

        # Follow the limb's upper side out of the parent.
        o, w = flat(out * rb), flat(db)
        a, b, c = w @ w, o @ w, (o * o).sum(1) - ra * ra
        reach = (np.sqrt((b * b - a * c).clip(0)) - b) / a
        line = out * rb + reach.clip(0)[:, None] * db
        # Wood fills an acute crotch, and two barks push each other up into a ridge.
        face = normal(flat(line))
        half = np.sqrt(((1 + (face * out).sum(1)) / 2).clip(0.04))
        fill = 0.34 * min(ra, rb) * np.minimum(1.6, 1 / half - 1) + 0.012 * min(1, rb / 0.07)
        return line + normal(face + out) * (fill * np.sin(turn) ** 0.6)[:, None]

    @staticmethod
    def wrap(kept, over, radius, length):
        """Carry the grain over `length` strips of crotch, in `over` edges, and close it on whole strips."""
        left, right = kept[0, 0], kept[-1, 1]
        have = abs(kept[:, 1] - kept[:, 0]).sum()
        # Too few strips would smear the bark over the crotch.
        want = max(math.tau * radius / STRIP - have, 0.7 * length)
        best = None
        for hi in range(math.ceil(right - 1e-6), math.ceil(right) + 3):
            for lo in range(math.floor(left + 1e-6), math.floor(left) - 3, -1):
                width = hi - right + left - lo
                if width < 0.12:
                    continue
                cost = abs(math.log(width / want))
                if best is None or cost < best[0]:
                    best = cost, hi, lo, width
        _, hi, lo, width = best
        seam = round(over * (hi - right) / width)
        seam = min(over - (left - lo > 1e-6), max(int(hi - right > 1e-6), seam))
        u = np.empty((over, 2))
        for run, a, b in ((range(seam), right, hi), (range(seam, over), lo, left)):
            m = len(run)
            for i, e in enumerate(run):
                u[e] = a + (b - a) * i / m, a + (b - a) * (i + 1) / m
        return np.concatenate([kept, u])

    def settle(self, body, ring, begin, axis, up, low, slight=False):
        """Rows that turn the fork's bent outline into the limb's first plain ring.

        `low` marks the vertices that still stand on the last whole ring.
        """
        base = ring.v[~low].mean()
        rate = np.clip(self.strips(ring) * STRIP / (math.tau * body.width(begin)), 0.75, FINEST)
        points = np.array([self.p[i] for i in ring.ids])
        r = body.width(begin)
        reach = float(((points - body.at(begin)) @ axis).max()) + 0.32 * r
        end = min(body.length, begin + reach)
        first, _, angle = self.frame(points, body.at(begin), axis)
        even = np.arange(len(angle)) * math.tau / len(angle)
        even += (angle - even).mean()
        angle = angle + (even - angle) * 0.55
        way = body.direction(end)
        first = normal(first - (first @ way) * way)
        goal = self.plain(body, end, first, np.cross(way, first), angle)
        span = np.linalg.norm(goal - points, axis=1)[:, None]
        leave = np.where(low[:, None], normal(up * 0.75 + axis * 0.5), axis)
        v1 = base + span[low].mean() * rate / TILE
        # The grain breaks over the crotch, so measure its height back from the plain ring.
        ring.v[~low] = v1 - span[~low, 0] * rate / TILE
        rows = self.detail.blend if r > 0.045 and not slight else max(1, self.detail.blend // 2)
        prev = ring
        for k in range(1, rows + 1):
            # The first row hugs the crotch, so the ridge stays narrow.
            t = (k / rows) ** 1.35
            h = [2 * t**3 - 3 * t**2 + 1, t**3 - 2 * t**2 + t, -2 * t**3 + 3 * t**2, t**3 - t**2]
            p = h[0] * points + h[1] * span * leave * 0.9 + h[2] * goal + h[3] * span * way * 0.9
            u = self.relax(ring.u, 0.5 * t)
            v = ring.v * (1 - t) + v1 * t
            crease = np.where(low, 1, 1 - 0.38 * (1 - t) ** 2)[:, None]
            new = self.ring(p, body.tint * crease, u, v)
            self.bridge(prev, new)
            prev = new
        return prev, end

    def stop(self, branch, ring):
        """A snapped end shows torn wood. An old scar has rolled its bark over the hole."""
        points = np.array([self.p[i] for i in ring.ids])
        centre, axis, r = branch.path[-1], branch.direction(branch.length), branch.width(branch.length)
        rng = np.random.default_rng(int(abs(centre * 1e4).sum()))
        if branch.end == "broken":
            jag = rng.uniform(-0.1, 1.15, len(points)) * r
            rim = centre + (points - centre) * 0.9 + axis * jag[:, None]
            hole = centre + (points - centre) * 0.42 + axis * (jag * 0.35 - 0.2 * r)[:, None]
            tone, deep = np.array([0.95, 0.80, 0.60]), np.array([0.52, 0.42, 0.30])
        else:
            rim = centre + (points - centre) * 0.74 + axis * 0.24 * r
            hole = centre + (points - centre) * 0.36 - axis * 0.16 * r
            tone, deep = np.asarray(branch.tint) * 0.74, np.array([0.17, 0.14, 0.11])
        for p, tint in ((rim, tone), (hole, deep)):
            v = ring.v + np.linalg.norm(p - np.array([self.p[i] for i in ring.ids]), axis=1) / TILE
            new = self.ring(p, tint, ring.u, v)
            self.bridge(ring, new)
            ring = new
        self.close(ring, centre - axis * 0.3 * r, deep)

    def twig(self, path, radius, tint, foot=1.5, blunt=False):
        """A three-sided shoot that swells where it leaves its limb. It ends in a point, or `blunt` as a live twig does."""
        path = np.asarray(path, float)
        axis = normal(path[1] - path[0])
        side = normal(np.cross(axis, [0.31, 0.17, 0.93]))
        other = np.cross(axis, side)
        way = np.array([math.cos(a) * side + math.sin(a) * other for a in np.arange(3) * math.tau / 3])
        u = np.column_stack([np.arange(3), np.arange(1, 4)]) / 3
        ring, v = None, np.zeros(3)
        for k, p in enumerate(path if blunt else path[:-1]):
            r = radius * (foot if k == 0 else 1 - 0.55 * k / (len(path) - 1))
            new = self.ring(p + way * r, tint, u, v + np.linalg.norm(p - path[0]) / STRIP)
            if ring:
                self.bridge(ring, new)
            ring = new
        if blunt:
            self.tri(tuple(ring.ids), tuple(zip(ring.u[:, 0], ring.v)))
        else:
            self.close(ring, path[-1], tint)

    # --- output

    def make(self, name, material):
        uv = np.asarray(self.uv, np.float32).reshape(-1, 2)
        return mesh(name, material, np.asarray(self.p), np.asarray(self.f, np.int32), uv, np.asarray(self.c))
