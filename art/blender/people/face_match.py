"""Offline paired landmark and silhouette measurements, independent of Blender."""

import argparse
import hashlib
import json
import sys
import tomllib
from pathlib import Path

import numpy as np


def detect(model, images):
    """Run the same pinned detector, in still-image mode, once on each crop."""
    import mediapipe as mp

    catalogue = Path(__file__).resolve().parents[3] / "assets/catalog.toml"
    sources = tomllib.loads(catalogue.read_text())["asset"]
    source = next(a for a in sources if a["id"] == "mediapipe-face-landmarker")
    bundle = model.read_bytes()
    if hashlib.sha256(bundle).hexdigest() != source["sha256"]:
        raise ValueError("Unexpected Face Landmarker bundle")
    vision = mp.tasks.vision
    options = vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=bundle), num_faces=2
    )
    with vision.FaceLandmarker.create_from_options(options) as detector:
        result = []
        for image in images:
            frame = mp.Image(
                image_format=mp.ImageFormat.SRGB, data=np.array(image.convert("RGB"))
            )
            faces = detector.detect(frame).face_landmarks
            if len(faces) != 1 or len(faces[0]) != 478:
                raise ValueError(f"Expected one complete face, found {len(faces)}")
            result.append(np.array([(p.x, p.y) for p in faces[0]]) * image.size)
    oval = [e.start for e in vision.FaceLandmarksConnections.FACE_LANDMARKS_FACE_OVAL]
    return (*result, oval)


def edges(mask):
    """Midpoints of labelled mask transitions. Ignore the image frame and unmarked areas."""
    # 0 unknown, 1 background or hair, 2 face, 3 neck. Separate jaw from
    # neck, even where the jaw occludes part of the neck.
    if mask.ndim != 2 or not np.isin(mask, [0, 1, 2, 3]).all():
        raise ValueError("Use a single channel mask with labels 0 through 3")
    groups = {"face": [], "neck": []}
    for axis in (0, 1):
        a, b = np.moveaxis(mask, axis, 0)[:-1], np.moveaxis(mask, axis, 0)[1:]
        for key, change in (
            ("face", ((a == 2) | (b == 2)) & (a != b) & (a != 0) & (b != 0)),
            ("neck", ((a == 3) & (b == 1)) | ((b == 3) & (a == 1))),
        ):
            points = np.argwhere(np.moveaxis(change, 0, axis))[:, ::-1].astype(float)
            points[:, 1 - axis] += 0.5
            groups[key].extend(points)
    if not all(groups.values()):
        raise ValueError("Both the face and the neck must have visible boundaries")
    return {key: np.array(value) for key, value in groups.items()}


def paired_edges(actual, target):
    """Include both directions so a missing bulge cannot disappear from the score."""
    from scipy.spatial import cKDTree

    forward = cKDTree(target).query(actual)[1]
    backward = cKDTree(actual).query(target)[1]
    a = np.vstack((actual, actual[backward]))
    b = np.vstack((target[forward], target))
    return a, b, np.linalg.norm(a - b, axis=1)


def compare(target, cycles, target_mask, cycles_mask, oval):
    """Keep all 478 distances in the report. Use real edges for the outline solve."""
    height = target[152, 1] - target[10, 1]
    if height <= 0:
        raise ValueError("Expected an upright face")
    delta = np.linalg.norm(target - cycles, axis=1)
    summary = {
        "height_px": float(height),
        "mean_pct": float(100 * delta.mean() / height),
    }
    # The detector guesses the jaw and temples, especially on the far side.
    use = np.ones(len(target), bool)
    use[oval] = False
    pairs = {"features": (cycles[use], target[use])}
    source, goal = edges(cycles_mask), edges(target_mask)
    for key, a in source.items():
        p, q, d = paired_edges(a, goal[key])
        pairs[key] = p, q
        summary[key + "_max_pct"] = float(100 * d.max() / height)
        summary[key + "_worst_px"] = [p[d.argmax()].tolist(), q[d.argmax()].tolist()]
    return summary, pairs


def solve(views, penalty):
    """Fit shared controls from (pairs, pixel_jacobian, view_weight) for all views.

    The callable maps Nx2 render pixels to Nx2xK projected changes per unit
    of each of the K controls. Give a fixed budget to each group, regardless
    of how many pixels trace that border. Penalty is per-control damping.
    """
    left, right = [], []
    for pairs, jacobian, weight in views:
        for key, strength in (("features", 1), ("face", 2), ("neck", 1)):
            p, q = pairs[key]
            scale = np.sqrt(weight * strength / len(p))
            left.append(scale * jacobian(p).reshape(2 * len(p), len(penalty)))
            right.append(scale * (q - p).ravel())
    return np.linalg.lstsq(
        np.vstack([*left, np.diag(penalty)]),
        np.concatenate([*right, np.zeros(len(penalty))]),
        rcond=None,
    )[0]


def boundary(path, size):
    """Read the warm registration material against its neutral studio background."""
    from PIL import Image

    with Image.open(path) as image:
        if list(image.size) != size:
            raise ValueError(f"Expected a {size} crop for {path.name}")
        rgb = np.asarray(image.convert("RGB"), int)
    # Keep only the two outermost transitions. The lips and eyes can
    # have the same chroma as the background inside the silhouette.
    skin = rgb[:, :, 0] - rgb[:, :, 2] > 15
    left = np.argmax(skin, axis=1)
    right = skin.shape[1] - 1 - np.argmax(skin[:, ::-1], axis=1)
    left[~skin.any(1)] = right[~skin.any(1)] = -1
    return left, right


def traced_rows(trace, edge, width, columns=2):
    points = np.asarray(trace)
    if (
        points.ndim != 2
        or points.shape[1] != columns
        or len(points) < 2
        or not np.issubdtype(points.dtype, np.integer)
    ):
        raise ValueError("Trace at least two integer pixel coordinates")
    ys, xs = points[:, 0], points[:, 1]
    if (
        (np.diff(ys) <= 0).any()
        or ys[0] < 0
        or ys[-1] >= len(edge)
        or xs.min() < 0
        or xs.max() >= width
    ):
        raise ValueError("Trace rows must increase inside the crop")
    rows = np.arange(ys[0], ys[-1] + 1)
    if (edge[rows] < 0).any():
        raise ValueError("No visible guide on a traced row")
    return rows, np.interp(rows, ys, xs)


def profile(path, spec):
    """Compare corresponding visible arcs in both directions. Never bridge a hidden span."""
    size, height = spec["size"], spec["height_px"]
    if not 0 < height <= size[1] or not spec["arcs"]:
        raise ValueError("Expected a positive face height and at least one arc")
    edges = boundary(path, size)
    edge = edges[("left", "right").index(spec["facing"])]
    summary, distances = {}, []
    for name, trace in spec["arcs"].items():
        rows, x = traced_rows(trace, edge, size[0])
        target = np.column_stack((x, rows))
        actual = np.column_stack((edge[rows], rows))
        a, b, delta = paired_edges(actual, target)
        k = delta.argmax()
        summary[name] = {
            "mean_px": float(delta.mean()),
            "max_px": float(delta[k]),
            "worst_px": [a[k].tolist(), b[k].tolist()],
        }
        distances.extend(delta)
    summary["mean_pct"] = 100 * float(np.mean(distances)) / height
    summary["max_pct"] = 100 * float(np.max(distances)) / height
    return summary


def traced_masks(path, spec):
    width, height = spec["size"]
    left, right = boundary(path, spec["size"])
    target, actual = np.zeros((2, height, width), "u1")
    for label, key in enumerate(("face", "neck"), 2):
        trace = spec[key]
        rows, lo = traced_rows(trace, left, width, 3)
        hi = np.array(trace)[:, 2]
        hidden = (hi == -1).all()
        if not hidden and ((hi < 0).any() or (hi >= width).any()):
            raise ValueError("Trace the right edge on all rows or none")
        end = np.interp(rows, np.array(trace)[:, 0], hi)
        if not hidden and (lo >= end).any():
            raise ValueError("The left edge must precede the right edge")
        for y, x, last in zip(rows, lo, end):
            actual[y] = target[y] = 1
            actual[y, left[y] : right[y] + 1] = label
            target[y, round(x) : width if hidden else round(last) + 1] = label
            if hidden:
                cut = (max(left[y], round(x)) + right[y]) // 2
                actual[y, cut:] = target[y, cut:] = 0
    return target, actual


def turnaround(folder, spec):
    """Use an existing skin registration, without running the detector a second time."""
    report = {}
    for name in ("front", "three"):
        with np.load(folder / f"{name}_warp.npz") as data:
            ref, guide = data["goal"][:478], data["guide"][:478]
        if ref.shape != (478, 2) or guide.shape != ref.shape:
            raise ValueError(f"Missing landmarks in {name}")
        masks = traced_masks(folder / f"cycles_{name}_guide.png", spec[name])
        report[name], _ = compare(ref, guide, *masks, [])
    report["side"] = profile(folder / "cycles_side_guide.png", spec["side"])
    return report


def main():
    from PIL import Image

    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Also accepts profile TRACE.toml GUIDE.png or turnaround TRACE.toml FOLDER",
    )
    if sys.argv[1:2] in (["profile"], ["turnaround"]):
        parser.add_argument("mode", choices=("profile", "turnaround"))
        parser.add_argument("trace", type=Path)
        parser.add_argument("source", type=Path)
        args = parser.parse_args()
        spec = tomllib.loads(args.trace.read_text())
        result = (
            profile(args.source, spec["side"])
            if args.mode == "profile"
            else turnaround(args.source, spec)
        )
        print(json.dumps(result, indent=2))
        return
    for key in ("model", "target", "cycles", "target_mask", "cycles_mask", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    args = parser.parse_args()
    ref, render = Image.open(args.target), Image.open(args.cycles)
    if args.crop:
        x, y, w, h = args.crop
        if min(x, y) < 0 or min(w, h) <= 0 or x + w > ref.width or y + h > ref.height:
            parser.error("Crop must lie inside the target")
        ref = ref.crop((x, y, x + w, y + h))
    if abs(render.width * ref.height / ref.width - render.height) > 1:
        parser.error("Target crop and render must have the same aspect ratio")
    ref = ref.resize(render.size, Image.Resampling.LANCZOS)
    masks = [Image.open(path) for path in (args.target_mask, args.cycles_mask)]
    if any(im.size != render.size for im in masks):
        parser.error("Masks must be in render pixels")
    a, b, oval = detect(args.model, [ref, render])
    summary, pairs = compare(a, b, *map(np.asarray, masks), oval)
    np.savez_compressed(args.output, target=a, cycles=b, **pairs)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
