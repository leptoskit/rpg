"""One picture that shows a character from every side that matters, and a walk to loop.

    blender --background --factory-startup --python-exit-code 1 --python art/blender/sheet.py -- \\
        MODEL.glb OUT.png [--extra PICTURE LABEL ...] [--walk FRAMES_FOLDER]

The pictures come from `street.py`. `--extra` adds rows made elsewhere, such as
the engine's own renders. `--walk` writes the frames of one stride, ready for:

    ffmpeg -framerate 30 -i FRAMES_FOLDER/walk_%03d.png -c:v libx264 -crf 16 -pix_fmt yuv420p walk.mp4
"""

import argparse
import json
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blf
import bpy
import imbuf
import numpy as np

import face
import street

WIDE, GAP, LABEL = 3600, 12, 44
PAPER, INK = 0.93, 0.12
FACES = ("smile", "grin", "surprise", "worry", "frown", "say_aa")


def clips(model):
    """Each clip's length in seconds and its speed over the ground, from the GLB itself."""
    with open(model, "rb") as file:
        file.seek(12)
        size, _ = struct.unpack("<II", file.read(8))
        document = json.loads(file.read(size))
    last = lambda clip: max(document["accessors"][s["input"]]["max"][0] for s in clip["samplers"])
    return {clip["name"]: (last(clip), clip.get("extras", {}).get("metres_per_second", 0.0)) for clip in document["animations"]}


def rows(length):
    """(label, height, shots) for each row of the sheet. Shots share out the width."""
    # Faces are taken with pale sky behind them: skin and red walls are nearly one colour.
    body = dict(clip="idle", time=1.0, aim=0.64, distance=4.3, size=[560, 1000], fov=19)
    sky = dict(bone="Head", yaw=158, pitch=-4, sun=205, blur=2.8)
    close = dict(sky, clip="idle", time=0.0, aim=0.05, distance=1.42, turn=182, samples=96, size=[960, 1000])
    head = dict(sky, clip="faces", aim=0.045, distance=1.2, turn=176, size=[590, 640])
    step = dict(aim=0.62, distance=4.2, fov=20, yaw=-62, sun=-20, size=[590, 760])
    black = dict(solid=True, samples=8, aim=0.64, distance=4.3, fov=20, size=[504, 640])
    play = dict(aim=1.0, distance=4.5, pitch=12, fov=50, size=[2560, 1440])
    beats = lambda clip: [dict(step, clip=clip, time=length[clip][0] * k / 6) for k in range(6)]
    return [
        ("Front, side, back at noon. Face at noon and at golden hour.", [
            dict(body, yaw=0), dict(body, yaw=180, turn=90, sun=230), dict(body, yaw=180), close, dict(close, light="golden")]),
        ("Six expressions: " + ", ".join(FACES), [dict(head, time=face.SHAPES.index(name)) for name in FACES]),
        ("Walk, one stride", beats("walk")),
        ("Tiptoe, one stride", beats("tiptoe")),
        ("Standing about: waiting, scratching a calf, counting, a grin. Crouching. Carrying water in his hands.", [
            dict(step, clip=c, time=t, yaw=y, aim=a, sun=30) for c, t, y, a in (
                ("idle", 0.2, 12, 0.62), ("idle", 2.3, -20, 0.62), ("idle", 5.3, 15, 0.62), ("idle", 8.1, 8, 0.62), ("crouch", 1.6, -35, 0.42), ("carry", 0.5, 25, 0.62))]),
        ("Solid black: standing, side, walk, tiptoe, crouch, carry, run", [
            dict(black, clip=c, time=t, yaw=y) for c, t, y in (
                ("idle", 1, 0), ("idle", 1, 90), ("walk", 0.1, 62), ("tiptoe", 0.3, 62), ("crouch", 1.6, 62), ("carry", 0.3, 62), ("run", 0.2, 75))]),
        ("His real size in play, and the first again in greyscale: cut from 2560 x 1440, camera 4.5 m behind, 50 degree view", [
            dict(play, clip="walk", time=0.35, yaw=168), dict(play, clip="run", time=0.2, yaw=172, light="golden"),
            dict(play, clip="walk", time=0.35, yaw=168, grey=True)]),
    ]


def load(path):
    image = bpy.data.images.load(path)
    image.colorspace_settings.name = "Non-Color"
    wide, tall = image.size
    pixels = np.empty(wide * tall * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(tall, wide, 4)[::-1, :, :3]


def grey(picture):
    linear = np.where(picture <= 0.04045, picture / 12.92, ((picture + 0.055) / 1.055) ** 2.4)
    light = linear @ np.array([0.2126, 0.7152, 0.0722])
    return np.repeat(np.where(light <= 0.0031308, light * 12.92, 1.055 * light ** (1 / 2.4) - 0.055)[..., None], 3, 2)


def shrink(picture, wide):
    """Scales a picture to a width by averaging, which keeps fine lines honest."""
    tall = round(picture.shape[0] * wide / picture.shape[1])
    for axis, size in ((0, tall), (1, wide)):
        picture = np.moveaxis(picture, axis, 0)
        edge = np.linspace(0, len(picture), size + 1)
        total = np.concatenate([np.zeros_like(picture[:1]), np.cumsum(picture, 0, dtype=np.float64)])
        low = np.minimum(edge.astype(int), len(picture) - 1)
        at = total[low] + (edge - low)[:, None, None] * picture[low]
        picture = np.moveaxis(np.diff(at, axis=0) / np.diff(edge)[:, None, None], 0, axis)
    return picture


def label(text):
    image = imbuf.new((WIDE, LABEL))
    with blf.bind_imbuf(0, image):
        blf.size(0, 26)
        blf.color(0, 1, 1, 1, 1)
        blf.position(0, GAP, 12, 0)
        blf.draw_buffer(0, text)
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "label.png")
        image.filepath = path
        imbuf.write(image, filepath=path)
        ink = load(path)[..., :1]
    return PAPER + (INK - PAPER) * np.repeat(ink, 3, 2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("out")
    parser.add_argument("--extra", nargs=2, action="append", default=[], metavar=("PICTURE", "LABEL"))
    parser.add_argument("--walk", metavar="FOLDER")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    length = clips(options.model)
    if options.walk:
        os.makedirs(options.walk, exist_ok=True)
        seconds, speed = length["walk"]
        street.shoot(options.model, options.walk, [dict(
            out="walk", clip="walk", frames=round(seconds * 30), speed=speed, ground=speed * seconds, yaw=-58, aim=0.66, distance=4.4,
            fov=20, size=[900, 1200], samples=32, light="golden", sun=-15)])
        return
    sheet = []
    with tempfile.TemporaryDirectory() as folder:
        plan = rows(length)
        shots = [dict(shot, out=f"{r}_{k}.png") for r, (_, row) in enumerate(plan) for k, shot in enumerate(row)]
        street.shoot(options.model, folder, shots)
        for r, (text, row) in enumerate(plan):
            pictures = [load(os.path.join(folder, f"{r}_{k}.png")) for k in range(len(row))]
            for k, shot in enumerate(row):
                if shot.get("grey"):
                    pictures[k] = grey(pictures[k])
            if row[0]["size"][0] > 2000:  # play pictures are cut, never scaled
                wide = (WIDE - GAP * (len(row) + 1)) // len(row)
                pictures = [p[300:1200, 1280 - wide // 2 : 1280 - wide // 2 + wide] for p in pictures]
            else:
                share = (WIDE - GAP * (len(row) + 1)) / sum(p.shape[1] for p in pictures)
                pictures = [shrink(p, int(p.shape[1] * share)) for p in pictures]
            sheet.append((text, pictures))
    sheet += [(text, [shrink(load(path), WIDE - 2 * GAP)]) for path, text in options.extra]
    page = []
    for text, pictures in sheet:
        page.append(label(text))
        tall = max(p.shape[0] for p in pictures)
        strip, x = np.full((tall + GAP, WIDE, 3), PAPER), GAP
        for p in pictures:
            strip[: p.shape[0], x : x + p.shape[1]] = p
            x += p.shape[1] + GAP
        page.append(strip)
    page = np.concatenate(page)
    image = bpy.data.images.new("sheet", WIDE, len(page))
    image.colorspace_settings.name = "Non-Color"
    pixels = np.ones((len(page), WIDE, 4), dtype=np.float32)
    pixels[..., :3] = page[::-1]
    image.pixels.foreach_set(pixels.ravel())
    image.filepath_raw, image.file_format = os.path.abspath(options.out), "PNG"
    image.save()
    print("sheet", WIDE, "x", len(page))


if __name__ == "__main__":
    main()
