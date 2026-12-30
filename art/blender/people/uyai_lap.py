"""Fit both layers over Uyai's folded legs, on the reduced meshes used by the game."""

import argparse
import shutil
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip_proof
import cloth
import cloth_normals
import game
import studio
import uyai
import uyai_wrap
import wrap_clips
from boy_lap import UP, WRAPPER, append
from close_hair import read
from lap_shape import accessor
from motion_proof import coords
from sculpt import smooth

FRAMES = (0, 12, 18, 23, 28, 32, 36, 40, 48)
STRIDES = {"walk": range(0, 48, 5), "run": range(0, 37, 2)}
PANELS = (
    *(f"Fold {i}" for i in FRAMES[1:-1]),
    cloth.SEAT_SHAPE,
    *(f"{name} {i}" for name, keys in STRIDES.items() for i in keys),
)


def lap(rest, uv, posed, hip, knee, ease_mm, outside):
    """Drape from waist to knees, tuck the short side under the folded ankles."""
    z = rest[:, 2]
    u, v = uv.T
    inner = (v <= 0.622) & (z < 0.381)
    # The two edges overlap on her left. The lining has a welded side seam.
    angle = np.pi / 2 + 2 * np.pi * u + np.where(inner, 0, 0.53 * (u - 0.5))
    across, forward = np.sin(angle), np.cos(angle)
    front = smooth(-0.2, 0.71, forward)
    side = smooth(-0.44, -0.98, across)
    hem = np.where(inner, 0.232 + 0.007 * across, 0.201 + 0.006 * across)
    fall = np.clip((0.562 - z) / (0.562 - hem), 0, 1)
    # Follow the grain along the lap before turning down past the shins.
    t = [0, 0.12, 0.29, 0.42, 0.54, 0.64, 0.83, 1]
    near = np.interp(fall, t, [0.080, 0.101, 0.158, 0.203, 0.232, 0.245, 0.250, 0.260])
    rear = np.interp(
        fall, t, [-0.078, -0.085, -0.094, -0.101, -0.109, -0.116, -0.123, -0.125]
    )
    top = np.interp(fall, t, [0.208, 0.173, 0.152, 0.143, 0.123, 0.094, 0.044, 0.001])
    low = np.interp(fall, t, [0.208, 0.161, 0.119, 0.092, 0.076, 0.052, 0.023, 0.001])
    width = np.interp(fall, t, [0.098, 0.105, 0.114, 0.12, 0.125, 0.132, 0.136, 0.143])
    grain = 0.0035 * np.cos(13 * angle + 4 * fall) + 0.0022 * np.sin(
        21 * angle - 7 * fall
    )
    grain -= 0.008 * inner
    grain *= 1 - 0.88 * smooth(0.68, 0.95, across)
    grain += ease_mm * 0.001 * smooth(0.15, 0.50, fall)
    ease = smooth(0, 0.56, fall)
    raised = smooth(0.70, 0.42, fall)
    px = (width + grain) * across + 0.030 * front * ease - 0.044 * side * ease
    px += outside
    reach = np.sign(forward) * abs(forward) ** 0.84
    py = -((near + rear) / 2 + (near - rear) * reach / 2 + grain * forward)
    pz = low + front * (top - low) + grain * front * raised
    pz += (0.002 + 0.0018 * np.sin(angle * 11)) * smooth(0.82, 1, fall)
    # Both feet turn to her right. The lifted ankle carries one short
    # ridge out to the toes before the cotton drops back to the clay.
    foot = smooth(-0.41, -0.96, across) * smooth(0.170, 0.010, -py)
    px -= 0.101 * foot * smooth(0.39, 0.86, fall)
    py += 0.020 * foot * ease
    pz += 0.019 * foot * smooth(0.39, 0.64, fall) * smooth(1.0, 0.8, fall)
    folds = side * smooth(0.12, 0.48, fall) * smooth(0.91, 0.76, fall)
    fan = 24 * fall + 5 * forward + 1.9 * np.sin(4 * angle - 2 * fall)
    px -= 0.009 * folds * np.cos(fan)
    pz += 0.006 * folds * np.sin(fan)
    # Roll the lining under the hem where it meets the clay.
    tuck = smooth(0.88, 1, fall) * inner
    # Carry both pieces round the toes. The lining turns back inside
    # the outer hem so that the lower stripe continues round the heel.
    py += (
        np.where(inner, 0.020, 0.030)
        * smooth(0.64, 0.94, fall)
        * smooth(0.055, 0.09, py)
    )
    goal = np.column_stack((px * (1 - 0.048 * tuck), py * (1 - 0.042 * tuck), pz))
    # Her knees advance first and draw out the front. The side eases
    # over the ankles only once the hip is close to the ground.
    bend = np.clip((-knee[1] + 0.0113) / 0.212, 0, 1)
    settle = np.clip((0.465 - hip[2]) / 0.354, 0, 1)
    progress = 0.72 * bend + 0.28 * settle
    spread = progress + (1 - progress) * 0.17 * smooth(0.08, 0.4, bend)
    goal[:, 0] = rest[:, 0] + (goal[:, 0] - rest[:, 0]) * spread
    goal[:, 1] = rest[:, 1] + (goal[:, 1] - rest[:, 1]) * bend
    goal[:, 1] -= 0.023 * front * np.sin(bend * np.pi)
    goal[:, 2] = (1 - settle) * z + settle * goal[:, 2]
    # At the deepest bend both legs are still inside the hem.
    goal[:, 2] -= smooth(0.52, 0.22, z) * 0.021 * np.sin(settle * np.pi)
    goal[:, 2] = np.maximum(0.0011, goal[:, 2])
    return posed + smooth(0.56, 0.494, z)[:, None] * (goal - posed)


def travel(rest, uv, posed, hip, legs, ease_mm, outside):
    """Stretch each band over the moving legs, preserving the overlap on the left."""
    z = rest[:, 2]
    u, v = uv.T
    inner = (v <= 0.622) & (z < 0.381)
    angle = np.pi / 2 + 2 * np.pi * u + np.where(inner, 0, 0.60 * (u - 0.5))
    # A vertical section through the hem needs to clear both shins even
    # when a raised heel has moved back behind the opposite calf.
    turn = np.arange(48) * np.pi / 24
    normals = np.column_stack((np.sin(turn), -np.cos(turn)))
    levels = np.linspace(-0.29, -0.05, 13)
    base = np.asarray(hip)
    legs = legs - base
    hulls = []
    for level in levels:
        influence = np.maximum(0, abs(legs[:, 2] - level) - 0.028)
        hulls.append(
            np.maximum(
                0.058, (legs[:, :2] @ normals.T - 1.5 * influence[:, None]).max(0)
            )
        )
    # Carry the tension from the leading knee up to the waist and
    # down to the hem. A section following just the bare shin would
    # pinch in immediately above each knee.
    hulls = np.asarray(hulls)
    for i in range(len(levels) - 2, -1, -1):
        hulls[i] = np.maximum(hulls[i], hulls[i + 1] - 0.006)
    for i in range(1, len(levels)):
        taper = np.clip((levels[i] - levels[i - 1]) / -levels[i - 1], 0, 1)
        hulls[i] = np.maximum(hulls[i], hulls[i - 1] + taper * (0.075 - hulls[i - 1]))
    # Rays from the centre of an inscribed disc to the tangent planes
    # give an even grid even as the leading leg changes sides.
    h = z - 0.460
    direction = np.column_stack((np.sin(angle), -np.cos(angle)))
    spacing = 0.026 - 0.006 * inner + 0.0027 * np.sin(13 * angle + 14 * z)
    spacing += ease_mm * 0.001
    planes = np.stack([np.interp(h, levels, row) for row in np.asarray(hulls).T], 1)
    radius = ((planes + spacing[:, None]) / (direction @ normals.T).clip(1e-4)).min(1)
    # At half weight the toe and knee swing in arcs while the two
    # surfaces interpolate in a straight line. Reserve ease in the rear
    # quarters of the hem and above the forward knee for that arc.
    front = smooth(0.27, 0.64, np.cos(angle)) * smooth(0.995, 0.86, np.cos(angle))
    radius += 0.020 * front * smooth(0.381, 0.314, z)
    radius += 0.006 * smooth(0.33, 0.76, -np.cos(angle)) * smooth(0.329, 0.241, z)
    # As the foot leaves the ground the heel swings up behind her.
    # A long triangle across this band cuts the arc on the lower levels.
    heel = 0.032 if ease_mm else 0.006
    radius += heel * smooth(0.55, 0.94, -np.cos(angle)) * smooth(0.358, 0.265, z)
    point = base + np.column_stack((radius[:, None] * direction, h))
    point[:, 0] += outside
    return posed + smooth(0.478, 0.359, z)[:, None] * (point - posed)


def turn_under(doc, data, part):
    """Give the overlapping ends a common stripe datum and nested side arcs."""
    attrs = part["attributes"]
    pos = accessor(doc, data, attrs["POSITION"])
    u, v = accessor(doc, data, attrs["TEXCOORD_0"]).T
    z = pos[:, 1]
    triangles = cloth_normals.field(doc, data, part["indices"]).reshape(-1, 3)
    woven = uyai_wrap.woven_piece(z, v, triangles)
    # Both ends take their colour from the same distance above the
    # bottom of the standing piece, even when one corner turns up.
    band = smooth(0.428, 0.345, z) * woven
    v += band * (np.minimum(0.999, 1 - (z - 0.194) / 0.59) - v)
    width, depth, centre = uyai_wrap.support(z)
    turn = u * 2 * np.pi + 0.6 * (u - 0.5)
    low = smooth(0.564, 0.512, z) * woven
    fold = low * smooth(0.178, 0.094, np.minimum(u, 1 - u))
    outside = 0.016 * low * smooth(0.853, 0.915, u)
    pos[:, 0] += fold * ((width + 0.003) * np.cos(turn) - pos[:, 0]) + outside
    pos[:, 2] += fold * (-centre - (depth + 0.015) * np.sin(turn) - pos[:, 2])
    # At the armholes the lining rolls back on itself. Leave room for
    # the shoulder to turn when she raises her hand to her mouth.
    facing = smooth(0.401, 0.371, v) * smooth(0.35, 0.37, v)
    facing *= smooth(0.598, 0.65, pos[:, 1]) * smooth(0.699, 0.675, pos[:, 1])
    pos[:, 0] += 0.0024 * facing * np.clip(pos[:, 0] / 0.058, -1, 1)
    active = np.unique(triangles[((fold + facing + outside)[triangles] > 0).any(1)])
    mesh = bpy.data.meshes.new("Turned corner")
    try:
        mesh.from_pydata(pos.tolist(), [], triangles.tolist())
        normals = accessor(doc, data, attrs["NORMAL"])
        for i in active:
            normals[i] = mesh.vertices[int(i)].normal
    finally:
        bpy.data.meshes.remove(mesh)
    bounds = doc["accessors"][attrs["POSITION"]]
    bounds.update(min=pos.min(0).tolist(), max=pos.max(0).tolist())
    return outside


def fit(actor, output, poses):
    _, doc, payload = read(actor)
    mesh = next(m for m in doc["meshes"] if m["name"] == WRAPPER)
    (part,) = mesh["primitives"]
    if mesh["extras"]["targetNames"] != list(cloth.HEM_SHAPES):
        raise ValueError("Expected four travel controls")
    data = bytearray(payload[8:])
    outside = turn_under(doc, data, part)
    attrs = part["attributes"]
    rest = accessor(doc, data, attrs["POSITION"]) @ np.asarray(UP).T
    # Appending each panel may reallocate the buffer behind these views.
    uv = accessor(doc, data, attrs["TEXCOORD_0"]).copy()
    ids = accessor(doc, data, attrs["JOINTS_0"]).copy()
    weights = accessor(doc, data, attrs["WEIGHTS_0"]).copy()
    # A chord across a coarse band falls inside the arc at the knee.
    # Compensate the two lowest levels in motion only.
    level = int(actor.stem.removeprefix("uyai_L"))
    ease_mm = (0, 0, 5, 14)[level]
    names = [doc["nodes"][i]["name"] for i in doc["skins"][0]["joints"]]
    for name, (pose, hip, knee) in zip(PANELS, poses, strict=True):
        matrices = np.asarray([pose[n] for n in names])[:, :3]
        skin = np.einsum("ij,ijab->iab", weights, matrices[ids])
        posed = (skin[:, :, :3] @ rest[..., None])[..., 0] + skin[:, :, 3]
        if name.split()[0] in STRIDES:
            goal = travel(rest, uv, posed, hip, knee, ease_mm, outside)
        else:
            goal = lap(rest, uv, posed, hip, knee, ease_mm, outside)
        delta = np.linalg.solve(skin[:, :, :3], (goal - posed)[..., None])[..., 0]
        if not np.isfinite(delta).all():
            raise ValueError("Failed to invert the seated cloth")
        mesh["extras"]["targetNames"].append(name)
        mesh["weights"].append(0.0)
        part["targets"].append({"POSITION": append(doc, data, delta @ np.asarray(UP))})
    cloth_normals.add_cloth_normals(doc, data)
    clip_proof.write(output, doc, data)
    game.inspect(output, expected_clips=["Stand"], profile=uyai, panels=PANELS)


def build(folder, motion, output):
    if folder.resolve() == output.resolve():
        raise ValueError("Use a separate folder for the fitted levels")
    output.mkdir(parents=True, exist_ok=True)
    for path in [
        *folder.glob("ict-*.txt"),
        *folder.glob("mhr-*.txt"),
        motion.parent / "sources.toml",
        motion.parent / "CREDITS.txt",
    ]:
        shutil.copyfile(path, output / path.name)
    sc = studio.new(1)
    sc.render.fps = 30
    _, doc, raw = read(motion)
    clips = {a["name"]: a for a in doc["animations"]}
    arm = clip_proof.load(sc, folder / "uyai_L0.glb", motion, {"sit_down", *STRIDES})
    bones = arm.pose.bones
    poses = []

    body = next(o for o in sc.objects if o.type == "MESH" and o.data.name == "Body")
    lower = coords(body)[:, 2] < 0.3
    deps = bpy.context.evaluated_depsgraph_get()

    def sample(frame, moving=False):
        sc.frame_set(int(frame), subframe=frame % 1)
        matrices = {b.name: b.matrix @ b.bone.matrix_local.inverted() for b in bones}
        knee = (
            coords(body.evaluated_get(deps))[lower]
            if moving
            else bones["calf_l"].head.copy()
        )
        poses.append((matrices, bones["pelvis"].head.copy(), knee))

    clip_proof.select_clip(sc, arm, "sit_down")
    for frame in FRAMES[1:]:
        sample(frame)
    basis = np.eye(len(PANELS))
    down = np.stack(
        [
            np.interp(np.arange(49), FRAMES, np.r_[0, c[: len(FRAMES) - 1]])
            for c in basis
        ],
        1,
    )
    pressed = {"sit_down": down, "get_up": down[::-1], "sit": down[[-1, -1]]}
    for name, keys in STRIDES.items():
        clip_proof.select_clip(sc, arm, name)
        _, times = wrap_clips.timeline(clips[name], doc, raw[8:])
        start = len(poses)
        for i in keys:
            sample(float(times[i]) * sc.render.fps, moving=True)
        # The final sample is the first pose translated by one stride.
        ids = [*range(start, len(poses)), start]
        clock = times[[*keys, -1]]
        pressed[name] = np.stack([np.interp(times, clock, c[ids]) for c in basis], 1)
    for path in sorted(folder.glob("uyai_L[0-3].glb")):
        fit(path, output / path.name, poses)
    sc = studio.new(1)
    sc.render.fps = 30
    actor = output / "uyai_L0.glb"
    library = output / "uyai_clips.glb"
    wrap_clips.build(
        sc,
        actor,
        motion,
        library,
        mesh_name=WRAPPER,
        include=set(pressed),
        panels=PANELS,
        pressed=pressed,
    )
    # Fit the surface normals to combinations that actually play.
    for path in sorted(output.glob("uyai_L[0-3].glb")):
        studio.new(1)
        _, doc, raw = read(path)
        data = bytearray(raw[8:])
        mesh = next(m for m in doc["meshes"] if m["name"] == WRAPPER)
        joints = [doc["nodes"][i]["name"] for i in doc["skins"][0]["joints"]]
        samples = cloth_normals.samples(path, library, mesh, joints, False)
        cloth_normals.fit(doc, data, mesh["primitives"][0], samples)
        clip_proof.write(path, doc, data)
        game.inspect(path, expected_clips=["Stand"], profile=uyai, panels=PANELS)
    _, doc, _ = read(library)
    clip_proof.stage(
        actor,
        library,
        output / "engine_uyai_actions.glb",
        {a["name"] for a in doc["animations"]},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("motion", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    build(args.folder, args.motion, args.output)
