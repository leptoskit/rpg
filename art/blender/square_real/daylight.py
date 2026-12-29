"""Compare patches of earth in two unscaled views of the Square."""

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from place.sheets import magick


def split(histogram):
    """Otsu threshold. Fit shade and sun separately for each image."""
    count = sum(histogram)
    total = sum(i * n for i, n in enumerate(histogram))
    below = weight = 0
    best = -1
    threshold = None
    for i, n in enumerate(histogram):
        below += i * n
        weight += n
        if weight and weight < count:
            score = (count * below - total * weight) ** 2 / (weight * (count - weight))
            if score > best:
                best = score
                threshold = i
    if threshold is None:
        raise ValueError("Uniform ground crop")
    return threshold


def measure(path):
    w, h = map(int, magick("identify", "-format", "%w %h", path).split())
    if abs(w * 9 - h * 16) > 8:
        raise ValueError("Expected the wide 16:9 camera")
    raw = magick(path, "-alpha", "off", "-depth", "8", "rgb:-")

    def crop(x0, y0, x1, y1):
        for y in range(round(y0 * h / 936), round(y1 * h / 936)):
            i = 3 * (y * w + round(x0 * w / 1664))
            j = 3 * (y * w + round(x1 * w / 1664))
            yield list(zip(raw[i:j:3], raw[i + 1 : j : 3], raw[i + 2 : j : 3], strict=True))

    # Keep the full encoded RGB precision until after choosing a percentile.
    def luma(box, ranks):
        pixels = sorted(0.2126 * r + 0.7152 * g + 0.0722 * b for row in crop(*box) for r, g, b in row)
        return [round(pixels[round((len(pixels) - 1) * f / 100)]) for f in ranks]

    def percentiles(box):
        # Earlier review rectangles were marked on a 1248 by 702 panel.
        return luma(tuple(v * 4 / 3 for v in box), (5, 25, 50, 75, 95))

    def brightness(rgb):
        r, g, b = rgb
        return (54 * r + 183 * g + 19 * b + 128) // 256

    rows = [[brightness(pixel) for pixel in row] for row in crop(281, 645, 1042, 921)]
    hist = [0] * 256
    for row in rows:
        for p in row:
            hist[p] += 1
    threshold = split(hist)
    spans = []
    for row in rows:
        length = 0
        for p in [*row, 0]:
            if p > threshold:
                length += 1
            else:
                if length * 1664 / w >= 3:
                    spans.append(length * 1664 / w)
                length = 0

    def coverage(t):
        return round(100 * sum(hist[t + 1 :]) / sum(hist), 1)

    bark = sorted((p for row in crop(1510, 328, 1614, 458) for p in row), key=brightness)

    def swatch(f):
        band = bark[round(len(bark) * (f - 0.02)) : round(len(bark) * (f + 0.02))]
        return [round(statistics.median(c)) for c in zip(*band)]

    return {
        "file": path.name,
        "luma_5_25_50_75_95": {
            "ground": percentiles((300, 470, 860, 670)),
            "forest": percentiles((330, 20, 630, 110)),
            "roof": percentiles((330, 130, 550, 200)),
            "trunk": percentiles((980, 350, 1130, 460)),
            "under_roof": percentiles((310, 382, 425, 414)),
            "between_roots": percentiles((1075, 452, 1125, 503)),
            "open_clay": percentiles((805, 420, 902, 442)),
        },
        "haze_luma_5_50_95": {
            "left_edge": luma((10, 80, 138, 370), (5, 50, 95)),
            "hall_shade": luma((356, 378, 644, 416), (5, 50, 95)),
            "far_huts": luma((1084, 430, 1344, 486), (5, 50, 95)),
        },
        "split": threshold,
        "bright_percent": coverage(threshold),
        "median_span_at_1664": round(statistics.median(spans), 1) if spans else 0,
        "above_155_percent": coverage(155),
        "bark_17th": swatch(0.17),
        "bark_87th": swatch(0.87),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path, nargs="+")
    for source in parser.parse_args().images:
        print(json.dumps(measure(source)))
