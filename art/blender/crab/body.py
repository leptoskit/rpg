"""Put the crab together: one light mesh with a joint for each part, and the dense parts its maps are baked from."""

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
    "merus": part(an.MERUS, skin.leg(2.75, 2.1, 1, low=(0, 0.12)), (4, 90, 194, 358), **TUBE),
    "carpus": part(an.CARPUS, skin.leg(1.0, 1.5, 2, low=(0.12, 0.3), grey=0.3), (200, 46, 316, 152), **TUBE),
    "propodus": part(an.PROPODUS, skin.leg(1.9, 1.5, 3, low=(0.3, 0.85), grey=0.8), (200, 158, 316, 358), **TUBE),
    "dactyl": part(an.DACTYL, skin.leg(1.6, 0.75, 4, tip=1.0, low=(0.85, 1.0), grey=0.2), (322, 188, 392, 358), **TUBE),
    "palm": part(an.PALM, skin.palm, (450, 320, 838, 648), **TUBE),
    "finger": part(an.FINGER, skin.finger, (844, 440, 994, 648), **TUBE),
    "wrist": part(an.WRIST, skin.wrist, (450, 186, 698, 314), **TUBE),
    "arm": part(an.ARM, skin.arm, (704, 136, 904, 314), **TUBE),
}

# The bristles are a cut-out, and a cut-out is filtered for the GPU in its own way: they have small maps of their own.
HAIR, HAIR_SIZE = "crab_bristles", 128
SHELL = ("top", "front", "side", "belly")

# Where the front face is cut into columns, and the sheets into rows. Neighbours share the cuts of their edge, and
# the cuts lie along the marks: the lines of the face, and the grooves of the back.
_X = np.array(an.COLUMN) / an.HALF
ACROSS = np.concatenate([-_X[:0:-1], _X]) / 2 + 0.5
DOWN = np.array([0, 0.03, 0.10, 0.20, 0.30, 0.39, 0.45, 0.50, 0.56, 0.62, 0.72, 0.84, 0.93, 1])
FACE = [0, 0.05, 0.19, 0.37, 0.44, an.LIP_AT, 0.52, 0.72, 0.88, 1]
ROUND = np.unique(np.concatenate([DOWN, 1 + ACROSS, 2 + 1 - DOWN[::-1]]).round(9)) / 3
LEG = [0, 0.10, 0.35, 0.65, 0.89, 0.955, 1]
LOW = {
    "top": (ACROSS, DOWN),
    "front": (ACROSS, FACE),
    "side": (ROUND, [0, 0.05, 0.19, an.LIP_AT, 0.72, 1]),
    "belly": (ACROSS[[0, 3, 6, 9, 11, 13, 16, 19, 22]], [0, 0.35, 0.7, 1]),
    "jaw": ([0, 0.07, 0.18, 0.40, 0.65, 0.86, 1], [0, 0.035, 0.07, 0.17, an.LAP, an.LAP + 0.03, 0.50, 0.72, 0.88, 1]),
    "eye": (8, [0, 0.12, 0.33, 0.43, 0.54, 0.70, 0.86, 0.95, 1]),
    "coxa": (6, [0, 0.10, 0.45, 0.92, 1]),
    "tooth": (5, [0.02, 1]),
    "merus": (8, LEG),
    "carpus": (8, [0, 0.06, 0.25, 0.92, 1]),
    "propodus": (8, [0, 0.11, 0.33, 0.62, 0.87, 0.95, 1]),
    "dactyl": (6, [0, 0.05, 0.25, 0.50, 0.76, 1]),
    "palm": (16, [0, 0.014, 0.05, 0.12, 0.21, 0.31, 0.42, 0.51, 0.56, 0.63, 0.76, 0.90, 1]),
    "finger": (10, [0, 0.04, 0.12, 0.32, 0.55, 0.76, 0.92, 1]),
    "wrist": (10, [0, 0.03, 0.12, 0.35, 0.65, 0.90, 1]),
    "arm": (10, [0, 0.03, 0.12, 0.50, 0.92, 1]),
}
# The small claw is half the size, and needs fewer sides.
SMALL = {"palm": (12, LOW["palm"][1])}
# From four metres it is some fifty pixels across at 1440p: the same parts on the same joints, each cut as few times
# as will hold its outline. A part of a leg keeps a ring near each end: with one ring it is a spindle, half as broad
# as the leg it stands for. Four sides keep the whole breadth of a flat leg, where five do not.
_FAR = ACROSS[[0, 4, 7, 11, 15, 18, 22]]
_BACK = DOWN[[0, 2, 5, 8, 11, 13]]
FAR = {
    "top": (_FAR, _BACK),
    "front": (_FAR, [0, 0.19, an.LIP_AT, 0.72, 1]),
    "side": (np.unique(np.concatenate([_BACK, 1 + _FAR, 2 + 1 - _BACK[::-1]]).round(9)) / 3, [0, 0.19, 1]),
    "belly": (ACROSS[[0, 11, 22]], [0, 1]),
    "jaw": ([0, 0.5, 1], [0, an.LAP, 1]),
    "eye": (4, [0, 0.43, 0.70, 1]),
    "merus": (4, [0, 0.16, 0.88, 1]),
    "carpus": (4, [0, 0.14, 0.90, 1]),
    "propodus": (4, [0, 0.12, 0.90, 1]),
    "dactyl": (3, [0, 0.25, 1]),
    "palm": (6, [0, 0.21, 0.51, 0.63, 1]),
    "finger": (4, [0, 0.32, 1]),
    "wrist": (5, [0, 0.5, 1]),
    "arm": (4, [0, 0.20, 0.85, 1]),
}
LENGTH = {
    "finger": an.FINGER_LENGTH,
    "palm": an.PALM_LENGTH,
    "eye": an.EYE_LENGTH,
    "merus": 2.75,
    "carpus": 1.0,
    "propodus": 1.9,
    "dactyl": 1.6,
    "coxa": 0.75,
    "wrist": 1.15,
    "arm": 1.75,
}
SEGMENTS = ("merus", "carpus", "propodus", "dactyl")
# The way the broad side of a leg faces, and of an arm.
LEG_UP = 0.65 * UP + 0.76 * BACK
ARM_UP = UP - 0.4 * BACK
EYE_UP = np.array([1, 0.2, 0])


def world(p):
    """From (left, forward, up) to Blender, where the front is -Y and the ground is at 0."""
    return p * [1, -1, 1] + [0, 0, an.RIDE * CM]


def mirror(patch):
    return dataclasses.replace(patch, flip=not patch.flip)


class Crab:
    """Adds each part to one mesh, and remembers which joint carries it.

    `joints` gives each joint's parent, and where it starts and ends at rest, as (left, forward, up) in centimetres.
    A part that the level has no cuts for is left out.
    """

    def __init__(self, cuts):
        self.cuts = cuts
        self.mesh = kit.MeshData()
        self.bones = []
        self.hair = Batch()
        self.hair_bones = []
        self.joints = {"body": (None, np.array([0, 0, 2.0]), np.array([0, 1.0, 2.0]))}

    def joint(self, name, parent, a, b, right):
        side = [-1, 1, 1] if right else [1, 1, 1]
        self.joints[name] = (parent, a * side, b * side)

    def add(self, name, place, bone, *, right=False, tint=(1, 1, 1), cuts=None):
        cuts = cuts or self.cuts.get(name)
        if cuts is None:
            return
        before = self.mesh.count
        patch = PARTS[name]
        kit.add_low(
            self.mesh,
            mirror(patch) if right else patch,
            *cuts,
            lambda p: world(place(p) * ([-1, 1, 1] if right else [1, 1, 1])),
            np.asarray(tint),
        )
        self.bones += [bone] * (self.mesh.count - before)

    def limb(self, name, a, b, up, bone, *, wide=1.0, right=False, tint=(1, 1, 1), cuts=None):
        """Lay a part from joint to joint."""
        axes = an.frame(a, b, up)
        stretch = np.linalg.norm(b - a) / LENGTH[name]
        self.add(
            name,
            lambda p: a * CM + (p * [stretch, wide, wide]) @ axes,
            bone,
            right=right,
            tint=tint,
            cuts=cuts,
        )
        return axes

    def comb(self, a, b, axes, sign, root, high, bone, right):
        """A strip of bristles along one narrow edge of a part."""
        way = axes[1] * sign
        p = np.array(
            [[a + way * root[0], b + way * root[1]], [a + way * (root[0] + high), b + way * (root[1] + high * 0.6)]]
        )
        # Half a pixel in from each edge, so that the roots do not bleed into the tips.
        left, bottom, east, top = (k / HAIR_SIZE for k in (0.5, 0.5, HAIR_SIZE - 0.5, HAIR_SIZE - 0.5))
        uv = np.array([[[left, bottom], [east, bottom]], [[left, top], [east, top]]])
        self.hair.grid(world(p * CM) * ([-1, 1, 1] if right else [1, 1, 1]), (1, 1, 1), uv)
        self.hair_bones += [bone] * 4


def assemble(cuts=LOW, stand=an.STAND, claws=an.CLAWS):
    crab = Crab(cuts)
    near = cuts is LOW
    rng = np.random.default_rng(4)
    for name in SHELL:
        crab.add(name, lambda p: p, "body")
    for right in (False, True):
        s = "r" if right else "l"
        crab.add("jaw", lambda p: p, "body", right=right)
        base, way = (np.array(k) for k in an.EYES)
        tip = base + way / np.linalg.norm(way) * an.EYE_LENGTH
        crab.joint(f"eye_{s}", "body", base, tip, right)
        crab.limb("eye", base, tip, EYE_UP, f"eye_{s}", right=right)
        for leg, (lengths, wide) in an.LEGS.items():
            joints = an.reach(stand[leg], lengths)
            hip = joints[0]
            out = (joints[1] - hip) * [1, 1, 0.3]
            out /= np.linalg.norm(out)
            if near:
                crab.limb("coxa", hip - out * 0.55, hip + out * 0.2, UP, "body", wide=wide, right=right)
            parent = "body"
            for i, part_ in enumerate(SEGMENTS):
                bone = f"{leg}_{s}_{part_}"
                a, b = joints[i], joints[i + 1]
                crab.joint(bone, parent, a, b, right)
                parent = bone
                along = (b - a) / np.linalg.norm(b - a)
                shade = rng.uniform(0.80, 1.0) * np.array([1, rng.uniform(0.96, 1), rng.uniform(0.92, 1)])
                # Each part starts inside the one before it.
                axes = crab.limb(part_, a - along * 0.09 * wide, b, LEG_UP, bone, wide=wide, right=right, tint=shade)
                for sign, roots, high in COMBS.get(part_, ()) if near else ():
                    edge = a + along * 0.2, b - along * 0.15
                    crab.comb(*edge, axes, sign, np.array(roots) * wide, high * wide, bone, right)
        points, wide, _ = claws["right" if right else "left"]
        claw(crab, [np.array(p, float) for p in points], wide, s, right, near)
    return crab


# Which narrow edge the bristles stand on, how far out their roots are at each end, and how long they are.
COMBS = {
    "merus": ((-1, (0.30, 0.30), 0.13),),
    "propodus": ((-1, (0.24, 0.18), 0.30), (1, (0.24, 0.18), 0.14)),
    "dactyl": ((-1, (0.09, 0.02), 0.17), (1, (0.17, 0.02), 0.11)),
}
# Where the finger that moves is pinned to the palm, and where it ends: along the palm, then up its broad side.
PIN, FINGERTIP = (1.72, 0.50), (3.72, 0.02)


def claw(crab, points, size, s, right, near):
    shoulder, elbow, wrist, tip = points
    arm, hand, palm, finger = (f"claw_{s}_{k}" for k in ("arm", "wrist", "palm", "finger"))
    out = (elbow - shoulder) / np.linalg.norm(elbow - shoulder)
    broad = size if right else 0.62
    thick = max(broad, 0.72)
    small = None if right or not near else SMALL
    if near:
        crab.limb("coxa", shoulder - out * 0.45, shoulder + out * 0.25, UP, "body", wide=1.1 * thick, right=right)
    crab.joint(arm, "body", shoulder, elbow, right)
    axes = crab.limb("arm", shoulder, elbow, ARM_UP, arm, wide=thick * 1.05, right=right)
    # The front edge of the arm is a saw.
    for t in np.linspace(0.30, 0.90, 6) if near else ():
        a = shoulder + (elbow - shoulder) * t
        teeth(crab, a + axes[1] * 0.42 * thick, axes[1] + 0.3 * out, 0.12 * thick, arm, right)
    bend = (wrist - elbow) / np.linalg.norm(wrist - elbow)
    crab.joint(hand, arm, elbow, wrist, right)
    crab.limb("wrist", elbow - bend * 0.12 * size, wrist + bend * 0.06 * size, UP, hand, wide=broad, right=right)
    # The palm begins inside the wrist.
    start = wrist - bend * 0.12 * size - (tip - wrist) * 0.03
    crab.joint(palm, hand, wrist, tip, right)
    axes = crab.limb("palm", start, tip, UP, palm, wide=broad, right=right, cuts=small and small["palm"])
    scale = np.linalg.norm(tip - wrist) / an.PALM_LENGTH

    def on_palm(a, b):
        return wrist + np.array([a * scale, b * broad, 0]) @ axes

    # The upper finger turns on a pin at the top of the palm.
    pin, end = on_palm(*PIN), on_palm(*FINGERTIP)
    crab.joint(finger, palm, pin, end, right)
    blade = crab.limb("finger", pin, end, axes[1], finger, wide=broad, right=right)
    long = np.linalg.norm(end - pin)
    for i, high in enumerate((0.13, 0.22, 0.13, 0.19, 0.11, 0.09)) if near else ():
        t = i / 5
        a, b = on_palm(2.32 + 0.98 * t, -0.13 - 0.06 * t), on_palm(2.32 + 0.98 * t, 1)
        teeth(crab, a, b - a, high * broad, palm, right)
        # The finger's own teeth fall between those below it.
        x = 0.30 + 0.52 * t
        half = np.interp(x, [0, 0.17, 0.33, 0.5, 0.67, 0.83, 1], [0.40, 0.40, 0.36, 0.30, 0.22, 0.12, 0.02])
        a = pin + np.array([x * long, (0.30 * 4 * x * (1 - x) - half * 0.90) * broad, 0]) @ blade
        teeth(crab, a, -blade[1], high * 0.85 * broad, finger, right)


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


def build(material, hair, cuts=LOW):
    """The crab as one mesh, with its bristles if they have a material, and the joints that carry it.

    Each point's joint is its number in `joints`, kept on the mesh as `joint`.
    """
    crab = assemble(cuts)
    names = list(crab.joints)
    obj = crab.mesh.build("ghost_crab")
    obj.data.color_attributes[0].name = "tint"
    carried = np.array([names.index(bone) for bone in crab.bones], np.int32)[crab.mesh.kept]
    obj.data.attributes.new("joint", "INT", "POINT").data.foreach_set("value", carried)
    weld(obj)
    obj.data.materials.append(material)
    if hair and crab.hair.v:
        hair.use_backface_culling = False
        comb = crab.hair.make("bristles", hair)
        carried = np.array([names.index(bone) for bone in crab.hair_bones], np.int32)
        comb.data.attributes.new("joint", "INT", "POINT").data.foreach_set("value", carried)
        with bpy.context.temp_override(active_object=obj, selected_editable_objects=[obj, comb]):
            bpy.ops.object.join()
    for slot in obj.data.materials:
        # The glTF reader looks for the tint by this name.
        for node in slot.node_tree.nodes:
            if node.type == "VERTEX_COLOR":
                node.layer_name = "tint"
    return obj, crab.joints


def fill(maps):
    """Spread the baked colours into the gaps, so that no black creeps in when the map is seen small."""
    bare = maps["color"].sum(2) + maps["rough"].sum(2) == 0
    for _ in range(len(bare) // 24):
        for step, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
            take = bare & ~np.roll(bare, step, axis)
            for name in maps:
                maps[name][take] = np.roll(maps[name], step, axis)[take]
            bare &= ~take


# The maps of each level: their name, the cuts they are baked onto, how wide they are, and how far from the light
# mesh the dense one may lie.
MAPS = {"near": ("crab", LOW, SIZE, 0.0016), "far": ("crab_far", FAR, 256, 0.0030)}


def bake(folder, level="near", draft=False):
    """Bake every part once, each on its own, so that no ray from one can land on another.

    The far level is baked onto its own few faces, or its colours and its light would not be the near level's.
    """
    name, cuts, size, cage = MAPS[level]
    low, high = kit.MeshData(), kit.MeshData()
    for i, (part_, patch) in enumerate(PARTS.items()):
        if part_ not in cuts:
            continue
        apart = np.zeros(3) if part_ in SHELL else np.array([0.15 * (1 + i % 4), 0.15 * (i // 4), 0])

        def place(p, apart=apart):
            return world(p) + apart

        kit.add_low(low, patch, *cuts[part_], place)
        left, bottom, right, top = (round(k * SIZE * (0.8 if draft else 1.3)) for k in patch.rect)
        kit.add_high(high, patch, right - left, top - bottom, place)
    low, high = weld(low.build("low")), high.build("high")
    maps = kit.bake(low, high, size, cage=cage, ao_samples=12 if draft else 48, ao_distance=0.008)
    for obj in (low, high):
        bpy.data.objects.remove(obj)
    fill(maps)
    if level == "near":
        bristles(folder)
    return kit.save_maps(name, maps, str(folder))


def bristles(folder):
    """The maps of the bristles: a comb of hairs cut out of a small picture, flat and a little rough."""
    rgb, cover = skin.bristles(HAIR_SIZE, HAIR_SIZE)
    flat = np.ones((HAIR_SIZE, HAIR_SIZE, 3))
    maps = {"color": rgb, "normal": flat * (0.5, 0.5, 1), "ao": flat, "rough": flat * (0, 0.6, 0), "alpha": cover}
    return kit.save_maps(HAIR, maps, str(folder))


def worn(folder, level="near"):
    """The materials a level wears: the body's, and the bristles' if it has any."""
    skin_ = kit.pbr_material("crab", kit.load_maps(MAPS[level][0], str(folder)))
    if level != "near":
        return skin_, None
    return skin_, kit.pbr_material("bristles", kit.load_maps(HAIR, str(folder)), cutout=True)
