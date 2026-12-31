"""Rough marks from the detector, for refining by hand. Front and three-quarter only.

python detect.py <work> <face_landmarker.task>
"""

import sys
from pathlib import Path

import mediapipe as mp
import numpy as np
from PIL import Image

work = Path(sys.argv[1]).resolve()
target = work.parents[1] / "targets/target_uyai_turnaround.png"
task = sys.argv[2]
picture = Image.open(target).convert("RGB")
VIEWS = {"front": (0, 0, 690, 793), "three": (680, 0, 650, 793)}
options = mp.tasks.vision.FaceLandmarkerOptions(
    base_options=mp.tasks.BaseOptions(model_asset_path=task), num_faces=1
)
out = {}
with mp.tasks.vision.FaceLandmarker.create_from_options(options) as detector:
    for name, (x, y, w, h) in VIEWS.items():
        crop = picture.crop((x, y, x + w, y + h))
        found = detector.detect(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=np.asarray(crop))
        )
        if not found.face_landmarks:
            print(name, "no face")
            continue
        p = np.array(
            [(q.x * w + x, q.y * h + y, q.z * w) for q in found.face_landmarks[0]]
        )
        out[name] = p
        print(name, len(p), p[[468, 473]].round(1).tolist())
np.savez(work / "trace/detected.npz", **out)
