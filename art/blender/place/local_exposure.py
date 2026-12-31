"""Compare a scene-linear Cycles EXR with and without local exposure, before AgX."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

# The engine's `LocalExposure::natural()`: how many stops the surroundings are above middle grey, and how many
# stops things are lifted by there. `limits` is the most that anything is changed by, down and up.
NATURAL = {"curve": [[-2.75, 1.5], [-1, 0.45], [-0.6, 0], [1.5, -0.125], [3, 0]], "limits": [-0.375, 1.5]}


def mean(values, radius):
    """Square box with reflected borders and a cost independent of radius."""
    width = 2 * radius + 1
    for axis in (0, 1):
        values = np.swapaxes(values, 0, axis)
        padded = np.pad(values, ((radius + 1, radius), (0, 0)), mode="reflect")
        sums = np.cumsum(padded, axis=0, dtype=np.float64)
        values = np.swapaxes((sums[width:] - sums[:-width]) / width, 0, axis)
    return values


def illumination(log_y):
    """Self-guided filter in stops, with a window one tenth of the frame wide."""
    radius = max(1, round(0.05 * log_y.shape[1]))
    centre = mean(log_y, radius)
    variance = np.maximum(0, mean(log_y * log_y, radius) - centre * centre)
    # High contrast windows straddling a silhouette follow the original edge.
    weight = variance / (variance + 1.5**2)
    return mean(weight, radius) * log_y + mean((1 - weight) * centre, radius)


def chosen(settings):
    """The scene's own curve and limits, where its `look.json` gives them, and the engine's usual ones where not."""
    own = settings.get("local_exposure")
    return own if isinstance(own, dict) else NATURAL


def correction(rgb, lift=NATURAL):
    """Gain in stops for camera-exposed, scene-linear Rec.709 primaries."""
    luminance = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    log_y = np.log2(np.maximum(luminance, 1e-6) / 0.18)
    base = illumination(log_y)
    stops, lifts = np.array(lift["curve"], dtype=float).T
    # Retain the detail layer, with an extra eighth of its contrast. Let
    # that boost fall away over the curve's last stretch, as the engine does.
    detail = (log_y - base) * 0.125 * np.clip((stops[-1] - base) / (stops[-1] - stops[-2]), 0, 1)
    return np.clip(np.interp(base, stops, lifts) + detail, *lift["limits"])


def compare(source, look, out):
    import bpy

    scene = bpy.context.scene
    settings = json.loads(look.read_text())
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = settings["look"]
    scene.view_settings.exposure = settings["exposure_ev"]
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    image = bpy.data.images.load(str(source.resolve()))
    width, height = image.size
    if not image.is_float or not width or not height:
        raise ValueError("Expected a scene-linear floating point render")
    pixels = np.empty((height, width, 4), dtype=np.float32)
    image.pixels.foreach_get(pixels.ravel())
    rgb = pixels[..., :3]
    stops = correction(rgb * 2 ** settings["exposure_ev"], chosen(settings))
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    image.save_render(str(out / f"{source.stem}_before.png"), scene=scene)
    rgb *= np.exp2(stops[..., None])
    image.pixels.foreach_set(pixels.ravel())
    image.save_render(str(out / f"{source.stem}_after.png"), scene=scene)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("look", type=Path)
    parser.add_argument("out", type=Path)
    compare(**vars(parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])))
