"""Keep Dad's skin under his cloth at levels 2 and 3, in every clip.

    blender -b -t 4 --factory-startup --python-exit-code 1 \
      -P art/blender/people/far_cover.py -- OUTPUT_DIR CLIPS.glb [CLIPS.glb ...] \
      --actors dad_L2.glb dad_L3.glb

A flat face of a coarse cloth cuts under the chest or the thigh it lies over,
and the skin is as coarse. Skin that no frame ever bares sinks out of the way,
where nobody can see it move. The cloth rises only where the skin beside it is
bare at other times. This runs after hem_cover.py and before cloth_normals.py.
dad_proof.py skin measures the result with closer samples and more frames.
"""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip_proof
import cloth
import studio
import wrap_clips
from close_hair import read
from efiong_proof import LEG, TRUNK, lattice
from lap_shape import accessor
from sash_cover import primitive

AXES = np.array([1, -1, 1])
# How far the cloth stands off his skin at each level, in metres.
ROOM = {2: 0.003, 3: 0.006}
# Skin is looked for this far outside the cloth, in metres. Further out, the
# cloth under it is the other side of a crease.
REACH = 0.030
# Cloth this far over his skin hides it.
OVER = 0.12
# Misses smaller than this need no further pass.
SLACK = 0.0002
# The most that hidden skin sinks, in metres.
SINK = 0.025
# Deep bends open his wrapper at the waist and the knee at every level, the
# nearest included. The game does not play them for him. Lifting the far
# cloth over them would leave it standing off him everywhere else.
DEEP = ("lift", "set_down", "pick_up", "put_down")


class Poses:
    """The joint transforms and the cloth weights of every clip, for any level.

    Each row is the frame, the transforms, the weights and whether they are
    the weights that the cloth is cut for.
    """

    def __init__(self, actor, libraries, step):
        doc = read(actor)[1]
        self.names = [doc["nodes"][j]["name"] for j in doc["skins"][0]["joints"]]
        self.clips = {}
        for library in libraries:
            sc = studio.new(1)
            sc.render.fps = 30
            source = read(library)[1]["animations"]
            names = [a["name"] for a in source if a["name"] not in self.clips]
            driven = {
                a["name"]
                for a in source
                if any(c["target"]["path"] == "weights" for c in a["channels"])
            }
            arm = clip_proof.load(sc, actor, library, names)
            for obj in [o for o in sc.objects if o != arm]:
                bpy.data.objects.remove(obj, do_unlink=True)
            bones = [arm.pose.bones[name] for name in self.names]
            inverse = [bone.bone.matrix_local.inverted() for bone in bones]
            for name in names:
                end = clip_proof.select_clip(sc, arm, name)
                rows = []
                # A stride or a stoop is over in a second. Look at it closer.
                pace = min(step, max(1, round(end / 18)))
                for frame in np.unique(np.r_[np.arange(0, end, pace), end]):
                    sc.frame_set(int(frame), subframe=frame % 1)
                    joints = [(b.matrix @ i)[:3] for b, i in zip(bones, inverse)]
                    joints = np.array(joints)
                    weights = np.array(cloth.resting_weights(*wrap_clips.ankles(arm)))
                    rows.append((frame, joints, weights, True))
                    # The engine plays the weights in the file. The shared clips
                    # have none yet, so the cloth bends with the joints alone.
                    if name not in driven and weights.any():
                        rows.append((frame, joints, 0 * weights, False))
                self.clips[name] = rows


class Dressed:
    """The cloth of one level, and points all over the skin it has to cover."""

    def __init__(self, actor, pitch=0.012):
        _, self.doc, chunk = read(actor)
        self.data = bytearray(chunk[8:])
        part = self.part = primitive(self.doc, "Lap wrap")
        body = primitive(self.doc, "Body")
        self.names = [
            self.doc["nodes"][j]["name"] for j in self.doc["skins"][0]["joints"]
        ]
        rest, _, self.mix = self.skin(part)
        self.rest = rest.astype(float)
        attrs = part["attributes"]
        # glTF counts V down from the top. wrap.cloth_maps counts up.
        self.drape = self.field(attrs["TEXCOORD_1"]) * [1, -1] + [0, 1]
        self.faces = self.field(part["indices"]).reshape(-1, 3).astype(int)
        self.seat = len(part["targets"]) - 1
        self.moves = np.stack(
            [self.vectors(t["POSITION"]) for t in part["targets"]]
        ).astype(float)

        place, skin_out, mix = self.skin(body)
        tri = self.field(body["indices"]).reshape(-1, 3).astype(int)
        # A hand on his lap or an arm at his side may lie outside the cloth.
        kinds = np.array(
            [0 if n in TRUNK else 1 if n.startswith(LEG) else 2 for n in self.names]
        )
        share = np.stack([mix[:, kinds == k].sum(1) for k in range(3)], 1)
        tri = tri[share[tri].sum(1).argmax(1) < 2]
        a, b, c = place[tri].transpose(1, 0, 2)
        area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
        tri, area = tri[area > 1e-8], area[area > 1e-8]
        which, spread = lattice(place[tri], pitch, ends=True)
        self.area = (area / np.bincount(which))[which]
        self.corner = tri[which]
        self.spread = spread
        # Where his legs are, and the part of them below the knee.
        names = ("calf", "foot", "ball")
        self.shin, self.leg = (
            np.einsum("nk,nk->n", spread, mix[:, mask].sum(1)[self.corner]) > 0.5
            for mask in (
                [n.startswith(names) for n in self.names],
                [n.startswith(LEG) for n in self.names],
            )
        )
        self.body = body
        self.place, self.skin_out, self.skin_mix = place.astype(float), skin_out, mix

    def field(self, index):
        from cloth_normals import field

        acc = self.doc["accessors"][index]
        if acc["type"] == "VEC2":
            return accessor(self.doc, self.data, index)
        return field(self.doc, self.data, index)

    def vectors(self, index):
        return self.field(index)[:, [0, 2, 1]] * AXES

    def skin(self, part):
        attrs = part["attributes"]
        joints = accessor(self.doc, self.data, attrs["JOINTS_0"]).astype(int)
        weights = accessor(self.doc, self.data, attrs["WEIGHTS_0"])
        mix = np.zeros((len(joints), len(self.names)))
        np.add.at(mix, (np.arange(len(joints))[:, None], joints), weights)
        return self.vectors(attrs["POSITION"]), self.vectors(attrs["NORMAL"]), mix

    def pose(self, joints, weights):
        """The cloth and his skin in one frame, with the transform of each cloth point."""
        bend = (self.mix @ joints.reshape(len(joints), -1)).reshape(-1, 3, 4)
        points = self.rest + np.einsum("i,ijk->jk", weights, self.moves)
        points = np.einsum("nij,nj->ni", bend[:, :, :3], points) + bend[:, :, 3]
        turn = (self.skin_mix @ joints.reshape(len(joints), -1)).reshape(-1, 3, 4)
        place = np.einsum("nij,nj->ni", turn[:, :, :3], self.place) + turn[:, :, 3]
        a, b, c = place[self.corner].transpose(1, 0, 2)
        out = np.cross(b - a, c - a)
        out /= np.linalg.norm(out, axis=1, keepdims=True)
        skin = np.einsum("nk,nkd->nd", self.spread, place[self.corner])
        return points, bend[:, :, :3], skin, out

    def surface(self, joints):
        """Every point of his skin in one frame, and the way out of him there."""
        turn = (self.skin_mix @ joints.reshape(len(joints), -1)).reshape(-1, 3, 4)
        place = np.einsum("nij,nj->ni", turn[:, :, :3], self.place) + turn[:, :, 3]
        out = np.einsum("nij,nj->ni", turn[:, :, :3], self.skin_out)
        return place, out / np.linalg.norm(out, axis=1, keepdims=True)

    def near(self, points, skin, out, room):
        """Each place where his skin is outside the cloth, or less than room under it.

        Yields the point of his skin, the face of the cloth, the place on it
        and how far it has to come out. Skin with more cloth over it is covered.
        """
        tree = BVHTree.FromPolygons(
            points.tolist(), self.faces.tolist(), all_triangles=True
        )
        low, high = points.min(0) - REACH, points.max(0) + REACH
        inside = np.flatnonzero(((skin > low) & (skin < high)).all(1))
        starts, ways = (skin + OVER * out).tolist(), (-out).tolist()
        for i in inside.tolist():
            hit, normal, face, far = tree.ray_cast(starts[i], ways[i], OVER + REACH)
            # Cloth seen from its back lies over something else.
            if hit and far > OVER - room + SLACK and normal.dot(Vector(ways[i])) < -0.2:
                yield i, face, hit, far - OVER + room

    def gaps(self, row, room):
        """What near finds in one pose: what the cloth has to clear, and the rest.

        Without its weights the cloth stays behind when he steps, and a calf
        swings through the back of it at every level, the nearest too. Only the
        weights can mend that. Such a frame leaves his legs out.
        """
        _, joints, weights, fitted = row
        points, bend, skin, out = self.pose(joints, weights)
        found = list(self.near(points, skin, out, room))
        astray = not fitted and any(
            self.shin[i] and lack > room + SLACK for i, _, _, lack in found
        )
        left = [one for one in found if astray and self.leg[one[0]]]
        found = [one for one in found if not (astray and self.leg[one[0]])]
        return points, bend, out, found, left


def hidden(him, frames):
    """Which points of the skin are under the cloth, or just through it, in every frame."""
    _, spot = np.unique(him.place.round(6), axis=0, return_inverse=True)
    spot = spot.ravel()
    always = np.isin(np.arange(len(him.place)), him.corner)
    for _, (_, joints, weights, _) in frames:
        points, _, _, _ = him.pose(joints, weights)
        place, out = him.surface(joints)
        tree = BVHTree.FromPolygons(
            points.tolist(), him.faces.tolist(), all_triangles=True
        )
        starts, ways = (place - REACH * out).tolist(), out.tolist()
        for i in np.flatnonzero(always).tolist():
            always[i] = tree.ray_cast(starts[i], ways[i], REACH + OVER)[0] is not None
    # A seam has two points in one place. They move together or not at all.
    return np.bincount(spot, ~always)[spot] == 0, spot


def normals(points, faces):
    surface = bpy.data.meshes.new("Far cloth")
    try:
        surface.from_pydata(points.tolist(), [], faces.tolist())
        surface.update()
        result = np.empty((len(points), 3), dtype="f")
        surface.vertices.foreach_get("normal", result.ravel())
    finally:
        bpy.data.meshes.remove(surface)
    return result


def sink_skin(him, frames, room):
    """Sink hidden skin by the most that any frame asks of it."""
    still, spot = hidden(him, frames)
    depth = np.zeros(len(him.place))
    for _, row in frames:
        for i, _, _, lack in him.gaps(row, room)[3]:
            corners = him.corner[i]
            depth[corners] = np.maximum(depth[corners], lack)
    worst = np.zeros(spot.max() + 1)
    np.maximum.at(worst, spot, depth * still)
    depth = np.minimum(worst[spot], SINK)
    him.place -= depth[:, None] * him.skin_out
    print(
        f"Sunk {(depth > 0).sum()} of {still.sum()} hidden points,",
        f"{1000 * depth.max():.1f} mm at the most",
        flush=True,
    )


def raise_cloth(him, frames, room):
    """Move each crossing by what the worst frame needs, until all keep half of room."""
    lap = him.drape[:, 1] < 0.66
    # Settle the frames that have ever been too near, then look at all again.
    check, watched = frames, {}
    for turn in range(30):
        found = 0
        # The seated shape moves by itself. Everything else moves the rest shape.
        move = np.zeros((2, len(him.rest), 3))
        size = np.zeros((2, len(him.rest)))
        worst = (0, None, 0)
        for one in check:
            name, row = one
            points, bend, out, near, _ = him.gaps(row, room)
            seated = row[2][him.seat]
            if near:
                watched[id(one)] = one
            for i, face, hit, lack in near:
                found += 1
                corners = him.faces[face]
                a, b, c = points[corners]
                axis = np.cross(b - a, c - a)
                share = np.array(
                    [
                        np.dot(axis, np.cross(v - w, np.array(hit) - w))
                        for w, v in ((b, c), (c, a), (a, b))
                    ]
                ) / np.dot(axis, axis)
                share = share.clip(0) / share.clip(0).sum()
                worst = max(worst, (lack, name, row[0]))
                # The least the corners can move for the face to come out that far.
                for corner, rise in zip(corners, lack * share / (share**2).sum()):
                    shape = int(lap[corner] and seated > 0.5)
                    rise /= seated if shape else 1
                    if rise > size[shape, corner]:
                        size[shape, corner] = rise
                        move[shape, corner] = rise * (bend[corner].T @ out[i])
        print(
            "Pass",
            turn,
            len(check),
            "poses",
            found,
            "places too near",
            *worst,
            flush=True,
        )
        clear = worst[0] < room / 2
        if clear and check is frames:
            return
        check = frames if clear else list(watched.values())
        him.rest += move[0]
        him.moves[him.seat] += move[1]
    raise ValueError(f"{found} places on his skin still lie too near the cloth")


def store(him):
    """Write the moved shapes, and normals that follow them."""
    from cloth_normals import field

    attrs = him.part["attributes"]

    def put(index, values):
        target = accessor(him.doc, him.data, index)
        target[:] = values[:, [0, 2, 1]] * [1, 1, -1]
        acc = him.doc["accessors"][index]
        if "min" in acc:
            acc.update(min=target.min(0).tolist(), max=target.max(0).tolist())

    before = him.vectors(attrs["POSITION"])
    moved = np.linalg.norm(him.rest - before, axis=1)
    near = np.isin(
        np.arange(len(moved)), him.faces[(moved[him.faces] > 1e-7).any(axis=1)]
    )
    old = field(him.doc, him.data, attrs["NORMAL"]).copy()
    put(attrs["POSITION"], him.rest)
    put(him.body["attributes"]["POSITION"], him.place)
    put(him.part["targets"][him.seat]["POSITION"], him.moves[him.seat])
    base = him.vectors(attrs["NORMAL"])
    base[near] = normals(him.rest, him.faces)[near]
    put(attrs["NORMAL"], base)
    # Keep each shape's own normals. cloth_normals.py fits them to the clips next.
    change = old - field(him.doc, him.data, attrs["NORMAL"])
    for target in him.part["targets"]:
        accessor(him.doc, him.data, target["NORMAL"])[:] += change
    return moved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("libraries", type=Path, nargs="+")
    parser.add_argument("--actors", type=Path, nargs="+", required=True)
    parser.add_argument("--step", type=int, default=8, help="Most frames between poses")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.output.mkdir(parents=True, exist_ok=True)
    poses = Poses(args.actors[0], args.libraries, args.step)
    frames = [
        (name, row)
        for name, rows in poses.clips.items()
        if name not in DEEP
        for row in rows
    ]
    for actor in args.actors:
        path = args.output / actor.name
        if path.exists():
            raise FileExistsError(path)
        level = {"dad_L2.glb": 2, "dad_L3.glb": 3}[actor.name]
        him = Dressed(actor, pitch=0.02)
        seat = him.moves[him.seat].copy()
        sink_skin(him, frames, ROOM[level])
        raise_cloth(him, frames, ROOM[level])
        seated = np.linalg.norm(him.moves[him.seat] - seat, axis=1)
        moved = store(him)
        clip_proof.write(path, him.doc, him.data)
        print(
            f"{path.name}: {(moved > 1e-7).sum()} of {len(moved)} crossings raised,",
            f"{1000 * moved.max():.1f} mm at the most standing,",
            f"{1000 * seated.max():.1f} mm seated",
            flush=True,
        )


if __name__ == "__main__":
    main()
