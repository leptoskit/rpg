"""Put the crab together: one light mesh, and the dense parts its maps are baked from."""

import dataclasses

import anatomy as an
import bmesh
import bpy
import kit
import numpy as np
import skin
from kit import Patch
from place.geometry import Batch

SIZE = 1024
CM = 0.01
UP, BACK = np.array([0, 0, 1.0]), np.array([0, -1.0, 0])


def part(shape, paint, box, **options):
    """A painted surface in centimetres, and its box in the map: left, bottom, right, top."""

    def at(u, v):
        return shape(u, v) * CM

    def painted(u, v, _):
        h, rgb, rough = paint(u, v, shape(u, v))
        return h * CM, np.clip(rgb, 0, 1), np.clip(rough, 0.05, 1)

    return Patch(at, painted, tuple(k / SIZE for k in box), **options)


TUBE = {"closed": True, "pole0": True, "pole1": True, "flip": True}
PARTS = {
    "top": part(an.top, skin.top, (4, 630, 444, 1020)),
    "front": part(an.front, skin.front, (4, 364, 444, 624), flip=True),
    "side": part(an.side, skin.side, (450, 830, 1020, 1020), flip=True),
    "belly": part(an.belly, skin.belly, (450, 654, 620, 824), flip=True),
    "jaw": part(an.jaw, skin.jaw, (626, 694, 716, 824), flip=True),
    "eye": part(an.EYE, skin.eye, (722, 674, 852, 824), **TUBE),
    "coxa": part(an.COXA, skin.coxa, (858, 740, 938, 824), **TUBE),
    "tooth": part(an.TOOTH, skin.tooth, (858, 690, 898, 730), closed=True, pole1=True, flip=True),
    "merus": part(an.MERUS, skin.leg(2.75, 2.1, 1), (4, 90, 194, 358), **TUBE),
    "carpus": part(an.CARPUS, skin.leg(1.0, 1.5, 2), (200, 46, 316, 152), **TUBE),
    "propodus": part(an.PROPODUS, skin.leg(1.9, 1.5, 3), (200, 158, 316, 358), **TUBE),
    "dactyl": part(an.DACTYL, skin.leg(1.6, 0.75, 4, tip=1.0), (322, 188, 392, 358), **TUBE),
    "palm": part(an.PALM, skin.palm, (450, 320, 838, 648), **TUBE),
    "finger": part(an.FINGER, skin.finger, (844, 440, 994, 648), **TUBE),
    "wrist": part(an.WRIST, skin.wrist, (450, 186, 698, 314), **TUBE),
    "arm": part(an.ARM, skin.arm, (704, 136, 904, 314), **TUBE),
}

BRISTLES = (326, 50, 440, 180)
SHELL = ("top", "front", "side", "belly")

# Where the front face is cut into columns, and the sheets into rows. Neighbours share the cuts of their edge.
_X = np.array([0, 0.18, 0.30, 0.40, 0.52, 0.80, 1.08, 1.34, 1.56, 1.72, 1.80]) / an.HALF
ACROSS = np.concatenate([-_X[:0:-1], _X]) / 2 + 0.5
DOWN = np.array([0, 0.025, 0.12, 0.26, 0.43, 0.62, 0.80, 0.93, 1])
ROUND = np.unique(np.concatenate([DOWN, 1 + ACROSS, 2 + 1 - DOWN[::-1]]).round(9)) / 3
LOW = {
    "top": (ACROSS, DOWN),
    "front": (ACROSS, [0, 0.05, 0.13, 0.29, 0.375, 0.42, 0.50, 0.70, 0.86, 1]),
    "side": (ROUND, [0, 0.05, 0.13, 0.42, 0.70, 1]),
    "belly": (ACROSS[::4], [0, 0.35, 0.7, 1]),
    "jaw": (4, [0, 0.12, 0.45, 0.85, 1]),
    "eye": (10, [0, 0.12, 0.33, 0.43, 0.54, 0.70, 0.86, 0.95, 1]),
    "coxa": (6, [0, 0.10, 0.45, 0.92, 1]),
    "tooth": (5, [0.02, 1]),
    "merus": (8, [0, 0.03, 0.10, 0.35, 0.65, 0.89, 0.955, 1]),
    "carpus": (8, [0, 0.06, 0.25, 0.92, 1]),
    "propodus": (8, [0, 0.03, 0.11, 0.33, 0.62, 0.87, 0.95, 1]),
    "dactyl": (6, [0, 0.05, 0.25, 0.50, 0.76, 1]),
    "palm": (18, [0, 0.014, 0.05, 0.12, 0.21, 0.31, 0.42, 0.51, 0.56, 0.63, 0.76, 0.90, 1]),
    "finger": (10, [0, 0.04, 0.12, 0.32, 0.55, 0.76, 0.92, 1]),
    "wrist": (10, [0, 0.03, 0.12, 0.35, 0.65, 0.90, 1]),
    "arm": (10, [0, 0.03, 0.12, 0.50, 0.92, 1]),
}


def world(p):
    """From (left, forward, up) to Blender, where the front is -Y and the ground is at 0."""
    return p * [1, -1, 1] + [0, 0, an.RIDE * CM]


def mirror(patch):
    return dataclasses.replace(patch, flip=not patch.flip)


class Crab:
    """Adds each part to one mesh, and remembers which joint carries it."""

    def __init__(self):
        self.mesh = kit.MeshData()
        self.bones = []
        self.hair = Batch()

    def add(self, name, place, bone, *, right=False, tint=(1, 1, 1), cuts=None):
        before = self.mesh.count
        patch = PARTS[name]
        kit.add_low(
            self.mesh,
            mirror(patch) if right else patch,
            *(cuts or LOW[name]),
            lambda p: world(place(p) * ([-1, 1, 1] if right else [1, 1, 1])),
            np.asarray(tint),
        )
        self.bones += [bone] * (self.mesh.count - before)

    def limb(self, name, a, b, up, bone, *, wide=1.0, right=False, tint=(1, 1, 1), cuts=None, long=None):
        """Lay a part from joint to joint."""
        axes = an.frame(a, b, up)
        length = {"finger": an.FINGER_LENGTH, "palm": an.PALM_LENGTH, "eye": an.EYE_LENGTH}.get(name) or {
            "merus": 2.75,
            "carpus": 1.0,
            "propodus": 1.9,
            "dactyl": 1.6,
            "coxa": 0.75,
            "wrist": 1.15,
            "arm": 1.75,
        }[name]
        stretch = (long or np.linalg.norm(b - a)) / length
        self.add(
            name,
            lambda p: a * CM + (p * [stretch, wide, wide]) @ axes,
            bone,
            right=right,
            tint=tint,
            cuts=cuts,
        )
        return axes

    def comb(self, a, b, axes, sign, root, high, right):
        """A strip of bristles along one narrow edge of a part."""
        way = axes[1] * sign
        p = np.array(
            [[a + way * root[0], b + way * root[1]], [a + way * (root[0] + high), b + way * (root[1] + high * 0.6)]]
        )
        left, bottom, east, top = (k / SIZE for k in BRISTLES)
        uv = np.array([[[left, bottom], [east, bottom]], [[left, top], [east, top]]])
        self.hair.grid(world(p * CM) * ([-1, 1, 1] if right else [1, 1, 1]), (1, 1, 1), uv)


def assemble(stand=an.STAND, claws=an.CLAWS):
    crab = Crab()
    rng = np.random.default_rng(4)
    for name in SHELL:
        crab.add(name, lambda p: p, "body")
    for right in (False, True):
        s = "r" if right else "l"
        crab.add("jaw", lambda p: p, "body", right=right)
        base, way = (np.array(k) for k in an.EYES)
        way = way / np.linalg.norm(way)
        crab.limb("eye", base, base + way * an.EYE_LENGTH, np.array([1, 0.2, 0]), f"eye_{s}", right=right)
        for leg, (lengths, wide) in an.LEGS.items():
            pose = stand[leg]
            joints = an.reach(pose[s] if isinstance(pose, dict) else pose, lengths)
            hip = joints[0]
            out = (joints[1] - hip) * [1, 1, 0.3]
            out /= np.linalg.norm(out)
            up = 0.65 * UP + 0.76 * BACK
            crab.limb("coxa", hip - out * 0.55, hip + out * 0.2, UP, f"{leg}_{s}_hip", wide=wide, right=right)
            for i, bone in enumerate(("merus", "carpus", "propodus", "dactyl")):
                a, b = joints[i], joints[i + 1]
                along = (b - a) / np.linalg.norm(b - a)
                shade = rng.uniform(0.80, 1.0) * np.array([1, rng.uniform(0.96, 1), rng.uniform(0.92, 1)])
                # Each part starts inside the one before it.
                axes = crab.limb(
                    bone, a - along * 0.09 * wide, b, up, f"{leg}_{s}_{bone}", wide=wide, right=right, tint=shade
                )
                for sign, roots, high in COMBS.get(bone, ()):
                    crab.comb(a + along * 0.2, b - along * 0.15, axes, sign, np.array(roots) * wide, high * wide, right)
        points, wide, _ = claws["right" if right else "left"]
        claw(crab, [np.array(p, float) for p in points], wide, s, right)
    return crab


# Which narrow edge the bristles stand on, how far out their roots are at each end, and how long they are.
COMBS = {
    "merus": ((-1, (0.30, 0.30), 0.13),),
    "propodus": ((-1, (0.24, 0.18), 0.30), (1, (0.24, 0.18), 0.14)),
    "dactyl": ((-1, (0.09, 0.02), 0.17), (1, (0.17, 0.02), 0.11)),
}


def claw(crab, points, size, s, right):
    shoulder, elbow, wrist, tip = points
    out = (elbow - shoulder) / np.linalg.norm(elbow - shoulder)
    broad = size if right else 0.62
    thick = max(broad, 0.72)
    crab.limb("coxa", shoulder - out * 0.45, shoulder + out * 0.25, UP, f"claw_{s}_arm", wide=1.1 * thick, right=right)
    axes = an.frame(shoulder, elbow, UP - 0.4 * BACK)
    crab.limb("arm", shoulder, elbow, UP - 0.4 * BACK, f"claw_{s}_arm", wide=thick * 1.05, right=right)
    # The front edge of the arm is a saw.
    for t in np.linspace(0.30, 0.90, 6):
        a = shoulder + (elbow - shoulder) * t
        teeth(crab, a + axes[1] * 0.42 * thick, axes[1] + 0.3 * out, 0.12 * thick, f"claw_{s}_arm", right)
    bend = (wrist - elbow) / np.linalg.norm(wrist - elbow)
    crab.limb(
        "wrist", elbow - bend * 0.12 * size, wrist + bend * 0.06 * size, UP, f"claw_{s}_wrist", wide=broad, right=right
    )
    # The palm begins inside the wrist.
    start = wrist - bend * 0.12 * size - (tip - wrist) * 0.03
    axes = crab.limb("palm", start, tip, UP, f"claw_{s}_palm", wide=broad, right=right)
    scale = np.linalg.norm(tip - wrist) / an.PALM_LENGTH

    def on_palm(a, b):
        return wrist + np.array([a * scale, b * broad, 0]) @ axes

    # The upper finger turns on a pin at the top of the palm.
    pin, end = on_palm(1.72, 0.50), on_palm(3.72, 0.02)
    blade = crab.limb("finger", pin, end, axes[1], f"claw_{s}_finger", wide=broad, right=right)
    long = np.linalg.norm(end - pin)
    for i, high in enumerate((0.13, 0.22, 0.13, 0.19, 0.11, 0.09)):
        t = i / 5
        a, b = on_palm(2.32 + 0.98 * t, -0.13 - 0.06 * t), on_palm(2.32 + 0.98 * t, 1)
        teeth(crab, a, b - a, high * broad, f"claw_{s}_palm", right)
        # The finger's own teeth fall between those below it.
        x = 0.30 + 0.52 * t
        half = np.interp(x, [0, 0.17, 0.33, 0.5, 0.67, 0.83, 1], [0.40, 0.40, 0.36, 0.30, 0.22, 0.12, 0.02])
        a = pin + np.array([x * long, (0.30 * 4 * x * (1 - x) - half * 0.90) * broad, 0]) @ blade
        teeth(crab, a, -blade[1], high * 0.85 * broad, f"claw_{s}_finger", right)


def teeth(crab, a, way, high, bone, right):
    way = way / np.linalg.norm(way)
    axes = an.frame(a, a + way, np.array([0.3, 1, 0.2]))
    crab.add("tooth", lambda p: a * CM + (p * high) @ axes, bone, right=right)


def weld(obj):
    """Join the sheets of the shell where they meet, so light runs over their edges."""
    edit = bmesh.new()
    edit.from_mesh(obj.data)
    bmesh.ops.remove_doubles(edit, verts=list(edit.verts), dist=2e-6)
    edit.to_mesh(obj.data)
    edit.free()
    obj.data.update()
    return obj


def build(material, hair):
    """The crab, and its bristles if they have a material."""
    crab = assemble()
    parts = [weld(crab.mesh.build("ghost_crab"))]
    parts[0].data.materials.append(material)
    if hair:
        hair.use_backface_culling = False
        parts.append(crab.hair.make("bristles", hair))
    for obj in parts:
        # The glTF reader looks for the tint by this name.
        obj.data.color_attributes[0].name = "tint"
        for node in obj.data.materials[0].node_tree.nodes:
            if node.type == "VERTEX_COLOR":
                node.layer_name = "tint"
    return parts[0], parts[-1] if hair else None


def fill(maps):
    """Spread the baked colours into the gaps, so that no black creeps in when the map is seen small."""
    bare = maps["color"].sum(2) + maps["rough"].sum(2) == 0
    for _ in range(SIZE // 24):
        for step, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
            take = bare & ~np.roll(bare, step, axis)
            for name in maps:
                maps[name][take] = np.roll(maps[name], step, axis)[take]
            bare &= ~take


def bake(folder, draft=False):
    """Bake every part once, each on its own, so that no ray from one can land on another."""
    low, high = kit.MeshData(), kit.MeshData()
    for i, (name, patch) in enumerate(PARTS.items()):
        apart = np.zeros(3) if name in SHELL else np.array([0.15 * (1 + i % 4), 0.15 * (i // 4), 0])

        def place(p, apart=apart):
            return world(p) + apart

        us, vs = LOW[name]
        kit.add_low(low, patch, us, vs, place)
        left, bottom, right, top = (round(k * SIZE * (0.8 if draft else 1.3)) for k in patch.rect)
        kit.add_high(high, patch, right - left, top - bottom, place)
    low, high = weld(low.build("low")), high.build("high")
    maps = kit.bake(low, high, SIZE, cage=0.0016, ao_samples=12 if draft else 48, ao_distance=0.008)
    for obj in (low, high):
        bpy.data.objects.remove(obj)
    fill(maps)
    left, bottom, right, top = BRISTLES
    rgb, cover = skin.bristles(right - left, top - bottom)
    box = np.s_[bottom:top, left:right]
    maps["color"][box], maps["normal"][box], maps["ao"][box] = rgb, (0.5, 0.5, 1), 1
    maps["rough"][box] = (0, 0.6, 0)
    # The bristles are cut out of the same picture as the body.
    maps["alpha"] = np.ones((SIZE, SIZE))
    maps["alpha"][box] = cover
    return kit.save_maps("crab", maps, str(folder))
