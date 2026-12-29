"""Offline paired landmark and silhouette measurements, independent of Blender."""

import argparse
import hashlib
import json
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


def compare(target, cycles, target_mask, cycles_mask, oval):
    """Keep all 478 distances in the report. Use real edges for the outline solve."""
    from scipy.spatial import cKDTree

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
        b = goal[key]
        # Both directions matter. A missing bulge can otherwise go unpenalised.
        forward = cKDTree(b).query(a)[1]
        backward = cKDTree(a).query(b)[1]
        p, q = np.vstack((a, a[backward])), np.vstack((b[forward], b))
        d = np.linalg.norm(p - q, axis=1)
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


def main():
    from PIL import Image

    parser = argparse.ArgumentParser(description=__doc__)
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
