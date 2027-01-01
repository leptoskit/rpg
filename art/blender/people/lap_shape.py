"""Transfer one settled lap to the warp grid at each game budget."""

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import clip_proof
import cloth
import cloth_normals
from close_hair import read
from skin_from_target import sample


def accessor(doc, data, index, *, raw=False):
    """View a dense Blender field. Opt in to stored integers for colour edits."""
    a = doc["accessors"][index]
    v = doc["bufferViews"][a["bufferView"]]
    if "sparse" in a or (a.get("normalized") and not raw):
        raise ValueError("Expected dense unquantised skin data")
    dtype = np.dtype(
        {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[a["componentType"]]
    )
    width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    return np.ndarray(
        (a["count"], width),
        dtype,
        data,
        v.get("byteOffset", 0) + a.get("byteOffset", 0),
        (v.get("byteStride", width * dtype.itemsize), dtype.itemsize),
    )


def panel(doc, data, primitive, bones):
    """Find the warp grid in UV1 and associate the fringe with its root."""
    a = primitive["attributes"]
    pos = accessor(doc, data, a["POSITION"])[:, [0, 2, 1]] * [1, -1, 1]
    uv = accessor(doc, data, a["TEXCOORD_1"]).copy()
    uv[:, 1] = 1 - uv[:, 1]
    ids = np.flatnonzero(uv[:, 1] < 0.66)
    tri = accessor(doc, data, primitive["indices"]).reshape(-1, 3)
    tri = tri[np.all(uv[tri, 1] < 0.66, axis=1)]
    ab, ac = (uv[tri[:, i]] - uv[tri[:, 0]] for i in (1, 2))
    panel_ids = np.unique(tri[np.abs(ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]) > 1e-7])
    x, y = [np.unique(col.round(5)) for col in uv[panel_ids].T]
    col, row = [
        np.rint(np.interp(s, steps, np.arange(len(steps)))).astype(int)
        for s, steps in zip(uv[ids].T, (x, y))
    ]
    roots = row * len(x) + col
    grid = np.full((len(y), len(x)), -1, int)
    grid.flat[roots[np.searchsorted(ids, panel_ids)]] = panel_ids
    if (grid < 0).any():
        raise ValueError(f"Incomplete panel {grid.shape}, {np.sum(grid < 0)} holes")
    names = [doc["nodes"][i]["name"] for i in doc["skins"][0]["joints"]]
    joints = accessor(doc, data, a["JOINTS_0"])[grid.ravel()]
    skin = accessor(doc, data, a["WEIGHTS_0"])[grid.ravel()]
    weights = np.stack([(skin * (joints == names.index(b))).sum(1) for b in bones], 1)
    if not np.allclose(weights.sum(1), 1, atol=1e-5):
        raise ValueError("Simulation is missing a cloth joint")
    return pos[grid], weights, ids, roots


def shape(
    rest, weights, posed, matrices, length=None, *, stations=None, ease_thigh=False
):
    """Invert the actual four-way skinning map at every warp and weft crossing.

    The lap is settled at Dad's length. A shorter cut is the top of it and ends
    higher on the shin: length is that cut below the roll, in metres.
    """
    from lap_pose import LENGTH, WIDTH

    length = length or LENGTH
    if length > LENGTH:
        raise ValueError("The settled lap is shorter than this cut")
    h, w, _ = posed.shape
    rows, cols = rest.shape[:2] if stations is None else (h, w)
    v, u = np.mgrid[0 : 1 : complex(rows), 0 : 1 : complex(cols)]
    goal = sample(posed, np.stack([u * (w - 1), v * (h - 1) * length / LENGTH], 2))
    # Interpolating across a bend shortens a thread. Restore its pitch
    # in the seated pose before undoing the five joint transforms.
    from thread_length import constrain, strain

    flat = np.stack((u * WIDTH, v * length), 2)
    if ease_thigh:
        # Open the fold under the right forearm before restoring the yarn pitch.
        goal[4, 18:22, 2] += 0.026
    if goal.shape != posed.shape or length < LENGTH:
        constrain(goal, flat)
    if stations is not None:
        import efiong_wrap
        import wrap

        goal = wrap.fit_grid(goal, stations)
        efiong_wrap.shape_far_lap(goal)
        u, v = np.meshgrid(*stations)
        flat = np.stack((u * WIDTH, v * length), 2)
        constrain(goal, flat)
    peak = max(np.max(abs(s)) for s in strain(goal, flat))
    if peak > 0.03:
        raise ValueError(f"Seated cut changes thread length by {peak:.2%}")
    print(f"Seated thread error {peak:.2%}", flush=True)
    goal = goal.reshape(-1, 3)
    transforms = (weights @ matrices.reshape(-1, 12)).reshape(-1, 3, 4)
    basis = np.linalg.solve(
        transforms[:, :, :3], (goal - transforms[:, :, 3])[..., None]
    )[..., 0]
    return basis - rest.reshape(-1, 3)


def trim(doc, binary, coverage):
    """Cut only whole triangles inside the intersection of all tested poses."""
    body = next(m for m in doc["meshes"] if m["name"] == "Body")
    (primitive,) = body["primitives"]
    position = accessor(doc, binary, primitive["attributes"]["POSITION"])
    with np.load(coverage) as tested:
        if not np.array_equal(tested["position"], position):
            raise ValueError("Coverage belongs to another skin")
        margin = tested["margin"]
        depth = tested["protrusion"]
    index = primitive["indices"]
    faces = accessor(doc, binary, index).reshape(-1, 3)
    inside = (margin[faces] > 0.030).all(1)
    if not inside.any() or inside.all():
        raise ValueError("No valid covered skin under the shoulder cloth")
    surviving = faces[~inside]
    # Leave a band of intact skin under the edge. Where it protrudes
    # through a fold, press it just behind the cloth along the same ray.
    boundary = np.unique(surviving)
    contact = boundary[(depth[boundary] > 0) & (margin[boundary] > 0.012)]
    normals = accessor(doc, binary, primitive["attributes"]["NORMAL"])
    position[contact] -= normals[contact] * (depth[contact, None] + 0.003)
    print("Inset seam", len(contact), "vertices", flush=True)
    faces[: len(surviving)] = surviving
    faces[len(surviving) :] = 0
    indices = doc["accessors"][index]
    indices["count"] = surviving.size
    if "min" in indices:
        indices["min"] = [int(surviving.min())]
        indices["max"] = [int(surviving.max())]
    print("Covered skin removed", int(inside.sum()), "triangles", flush=True)


def bake(actor, pose, output, coverage=None, profile="dad", length=None):
    """Keep the four existing walking keys, add one absolute seated cut."""
    if output.resolve() in {actor.resolve(), pose.resolve()}:
        raise ValueError("Write the dressed test to its own file")
    _, doc, payload = read(actor)
    node = next(i for i, n in enumerate(doc["nodes"]) if n.get("name") == "Lap wrap")
    mesh = doc["meshes"][doc["nodes"][node]["mesh"]]
    names = mesh["extras"]["targetNames"]
    if names != list(cloth.HEM_SHAPES):
        raise ValueError(f"Expected the original four cuts, found {names}")
    (p,) = mesh["primitives"]
    data = payload[8:]
    with np.load(pose) as sim:
        rest, wt, ids, roots = panel(doc, data, p, sim["bones"])
        stations = None
        thigh_normals = False
        ease_thigh = False
        blend = 1.0
        if profile == "efiong":
            import efiong_wrap
            import wrap

            cut = (rest.shape[1] - 1, rest.shape[0] - 1)
            thigh_normals = cut in wrap.CUTS[1:3]
            ease_thigh = cut == wrap.CUTS[2]
            # Blend from the near cut's gathered mesh to fully posed normals.
            if cut == wrap.CUTS[1]:
                blend = 0.5
            u, v = efiong_wrap.far_lap()
            if rest.shape[:2] == (len(v), len(u)):
                stations = u, v
        matrices = sim["matrices"][0]
        delta = shape(
            rest,
            wt,
            sim["positions"][0],
            matrices,
            length,
            stations=stations,
            ease_thigh=ease_thigh,
        )
    if thigh_normals:
        # Carry the extra yarn past the seated hem as well as the standing one.
        hem = slice(-rest.shape[1], None)
        joints = (wt[hem] @ matrices.reshape(-1, 12)).reshape(-1, 3, 4)
        delta[hem] -= np.linalg.solve(joints[:, :, :3], [0, 0, efiong_wrap.FRINGE])
    if not np.isfinite(delta).all():
        raise ValueError("Non-finite seated cut")
    binary = bytearray(data)
    if coverage:
        trim(doc, binary, coverage)

    def store(rows, kind):
        rows = np.asarray(rows, dtype="<f4")
        view = len(doc["bufferViews"])
        doc["bufferViews"].append(
            {"buffer": 0, "byteOffset": len(binary), "byteLength": rows.nbytes}
        )
        binary.extend(rows.tobytes())
        doc["accessors"].append(
            {
                "bufferView": view,
                "type": kind,
                "componentType": 5126,
                "count": len(rows),
                "min": rows.min(0).tolist(),
                "max": rows.max(0).tolist(),
            }
        )
        return len(doc["accessors"]) - 1

    # The narrow facings and frayed ends follow the same roots.
    xyz = np.zeros(
        (doc["accessors"][p["attributes"]["POSITION"]]["count"], 3), dtype="f"
    )
    xyz[ids] = delta[roots][:, [0, 2, 1]] * [1, 1, -1]
    if profile == "efiong":
        attrs = p["attributes"]
        efiong_wrap.seated_roll(
            xyz,
            accessor(doc, data, attrs["POSITION"]),
            accessor(doc, data, attrs["TEXCOORD_1"]),
            far=stations is not None,
            tuck=0.013 if ease_thigh else 0.011,
        )
    p["targets"].append({"POSITION": store(xyz, "VEC3")})
    # The two travelling takes are for the study. Game playback comes
    # exclusively from the separate library with the full set of controls.
    del doc["animations"]
    names.append(cloth.SEAT_SHAPE)
    mesh["weights"].append(0.0)
    if profile == "efiong":
        uv = accessor(doc, data, attrs["TEXCOORD_0"])
        drape = accessor(doc, data, attrs["TEXCOORD_1"])
        for name, move in zip(
            efiong_wrap.TAIL_KEYS, efiong_wrap.tail_shapes(uv, drape), strict=True
        ):
            p["targets"].append({"POSITION": store(move, "VEC3")})
            names.append(name)
            mesh["weights"].append(0.0)
    lap = None
    if stations is not None or thigh_normals:
        joint = (wt @ matrices.reshape(-1, 12)).reshape(-1, 3, 4)
        normals, seated = efiong_wrap.far_normals(
            rest + delta.reshape(rest.shape), joint
        )
        if thigh_normals:
            # Keep the original normals behind the seat and below the knees.
            keep = (seated[roots, 1] < -0.06) & (seated[roots, 2] > 0.40)
            ids, roots = ids[keep], roots[keep]
        lap = ids, normals[roots][:, [0, 2, 1]] * [1, 1, -1]
    cloth_normals.add_cloth_normals(doc, binary, lap=lap, lap_blend=blend)
    clip_proof.write(output, doc, binary)
    import importlib

    import game

    game.inspect(output, expected_clips=(), profile=importlib.import_module(profile))
    print(
        output.name,
        "grid",
        rest.shape,
        "targets",
        names,
        "vertices",
        len(ids),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("actor", type=Path)
    parser.add_argument("pose", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cover", type=Path)
    parser.add_argument("--profile", default="dad", help="Whose budgets to check")
    parser.add_argument("--length", type=float, help="Metres of his cut below the roll")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    bake(args.actor, args.pose, args.output, args.cover, args.profile, args.length)
