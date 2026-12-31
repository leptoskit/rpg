"""Fit the soft edges of a face to lines traced on a drawing.

The outlines place the bones. Inside them the drawing still shows where a lid,
a lip or the fold over an eye lies, and each of those is a row of vertices.
Every vertex in a row moves the least distance that puts it on its line in
each view that shows it. The move fades out within a few millimetres, so the
outlines keep what they placed. Both sides of the face move alike.
"""

import numpy as np
import refine

VIEWS = ("front", "three", "side")
# The turned view is drawn by hand as well, and agrees less with the front.
TRUST = (1.0, 0.6, 0.4)
# What it costs a vertex to move across, up and in depth. Depth costs most:
# the profile already places it, and a small disagreement between two views
# drawn by hand would otherwise become a large move forwards or back.
STIFFNESS = (0.1, 0.1, 0.8)
# A row of vertices keeps this much of its own weight where no other is near.
FLOOR = 0.3
# The last fit, for whoever draws it: name, view, vertices and their lines.
LAST = []
# The lining of the mouth and of the eye sockets, which the skin hides.
LINING = slice(11248, 14062)


def rings(faces, points, loop, steps):
    """The rows of vertices outside an edge loop, the nearest first."""
    beside = {}
    for face in faces:
        for vertex in face:
            beside.setdefault(vertex, set()).update(face)
    middle = points[loop].mean(0)[:2]
    seen, edge, out = set(loop.tolist()), set(loop.tolist()), []
    for step in range(steps):
        ahead = set().union(*(beside[v] for v in edge)) - seen
        seen |= ahead
        if step == 0:
            # A loop has two sides. The outer one is farther from its middle.
            reach = np.linalg.norm(points[loop][:, :2] - middle, axis=1)
            ids = np.array(sorted(ahead))
            near = np.linalg.norm(points[ids][:, None] - points[loop], axis=2).argmin(1)
            outer = np.linalg.norm(points[ids][:, :2] - middle, axis=1) > reach[near]
            ahead = set(ids[outer].tolist())
        edge = ahead
        out.append(np.array(sorted(edge)))
    return out


def rows(line, faces, points, landmarks):
    """The vertices of one line: marks, an edge loop, or a ring round a loop."""
    if "marks" in line:
        return np.array(landmarks)[line["marks"]]
    loop = refine.loop(faces, *line["loop"])
    if "ring" not in line:
        return loop
    around = rings(faces, points, loop, line["ring"])[-1]
    # Only the part over the eye folds.
    return around[points[around, 1] > points[loop, 1].mean() + 1.5]


def nearest(points, trace):
    """The closest point on a line for each point, and whether it is an end."""
    a, b = trace[:-1], trace[1:]
    along = b - a
    t = np.einsum("nsk,sk->ns", points[:, None] - a, along) / (along**2).sum(1)
    q = a + np.clip(t, 0, 1)[:, :, None] * along
    best = np.linalg.norm(points[:, None] - q, axis=2).argmin(1)
    pick = np.arange(len(points))
    t = t[pick, best]
    end = ((best == 0) & (t <= 0)) | ((best == len(a) - 1) & (t >= 1))
    return q[pick, best], end


def measure(head, traced, cameras, face):
    """Each line in each view: its vertices in the picture and where they belong."""
    out = []
    for line in traced:
        for i, view in enumerate(VIEWS):
            if view not in line:
                continue
            trace = np.array(line[view], float)
            if line.get("closed"):
                trace = np.vstack((trace, trace[:1]))
            at = face.project(head[line["rows"]], cameras[i])
            to, end = nearest(at, trace)
            # Past the end of an open line the drawing says nothing.
            keep = np.ones(len(at), bool) if line.get("closed") else ~end
            out.append((line, i, at, to, keep))
    return out


def moves(head, traced, cameras, face):
    """The smallest move of each vertex that satisfies the views that show it."""
    asked = {}
    for line, i, at, to, keep in measure(head, traced, cameras, face):
        across = face.rotation(*cameras[i][:3])[:2] * TRUST[i]
        gap = (to - at) * [1, -1] / cameras[i][3] * TRUST[i]
        for vertex, g in zip(line["rows"][keep], gap[keep]):
            asked.setdefault(int(vertex), (line["reach"], []))[1].append((across, g))
    ids = np.array(sorted(asked))
    step = np.empty((len(ids), 3))
    for k, vertex in enumerate(ids):
        a = np.vstack([across for across, _ in asked[vertex][1]])
        b = np.concatenate([g for _, g in asked[vertex][1]])
        step[k] = np.linalg.solve(a.T @ a + np.diag(STIFFNESS), a.T @ b)
    return ids, step, np.array([asked[v][0] for v in ids])


def report(head, traced, cameras, face):
    """Mean and worst distance of every line from its trace, in millimetres."""
    LAST.clear()
    table = {}
    for line, i, at, to, keep in measure(head, traced, cameras, face):
        d = np.linalg.norm(at - to, axis=1)[keep] / cameras[i][3]
        key = f"{VIEWS[i]} {line['name']}"
        table[key] = [round(float(d.mean()), 2), round(float(d.max()), 2)]
        print(f"Soft {key:22} mean {table[key][0]} worst {table[key][1]}", flush=True)
        LAST.append((line["name"], i, at[keep], np.array(line[VIEWS[i]], float)))
    return table


def lines(config, faces, head, landmarks):
    """Every traced line with the vertices that belong on it."""
    out = []
    for line in config["soft"]["line"]:
        line = dict(line, reach=line.get("reach", config["soft"]["reach"]))
        if "lid" in line:
            loop, trace = config["outlines"]["lids"]["front"][line["lid"]]
            line.update(loop=loop, front=trace, closed=True)
        line["rows"] = rows(line, faces[:11144], head[:11248], landmarks)
        out.append(line)
    return out


def fit(head, traced, config, cameras, face):
    """Put every soft line on its trace."""
    skin = slice(0, 11248)
    out = head.copy()
    for _ in range(config["soft"]["steps"]):
        ids, step, reach = moves(out, traced, cameras, face)
        gap = np.linalg.norm(out[skin][:, None] - out[ids], axis=2)
        weight = np.exp(-((gap / reach) ** 2))
        field = weight @ step / (weight.sum(1, keepdims=True) + FLOOR)
        face.mirror_skin(field)
        out[skin] += field
    # A lid that moved still lies on its eye.
    return refine.seat_eyes(
        head, out, refine.GLOBES, config["outlines"]["pupils"], cameras[0], face
    )


def carry(before, after):
    """Take the lining of the mouth and the eye sockets along with the skin.

    The skin was fitted and sculpted without it. Left behind, the lining shows
    through at the corners of the mouth.
    """
    moved = after[:11248] - before[:11248]
    ids = np.flatnonzero(np.linalg.norm(moved, axis=1) > 0.02)
    lining = np.arange(LINING.start, LINING.stop)
    for part in np.array_split(lining, 16):
        gap = np.linalg.norm(before[part][:, None] - before[ids], axis=2)
        weight = np.exp(-((gap / 2.5) ** 2))
        after[part] += weight @ moved[ids] / (weight.sum(1, keepdims=True) + 1e-3)
