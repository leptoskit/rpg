"""Her present head, in the frame the second version is fitted in.

    PEOPLE_SOURCES=<downloads> blender -b --factory-startup --python-exit-code 1 -P present.py -- <work>

Writes <work>/v1anchors.npz: every point of the head that uyai.py builds, in
millimetres from the middle of her eyes with Y up and Z forward, and the
points that carry her landmarks.
"""

import sys
from pathlib import Path

import numpy as np

PEOPLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PEOPLE))
sys.dont_write_bytecode = True
import face
import model
import studio
import uyai

# Her eyes, in millimetres of the game: up, and forward.
ANCHOR = [0, 883, 72]

work = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
studio.new(4)
_, head, *_ = model.build(uyai, studio.simple("Study", (0.32, 0.29, 0.27), 0.7))
points = head[:, [0, 2, 1]] * [1000, 1000, -1000] - ANCHOR
work.mkdir(parents=True, exist_ok=True)
with (work / "v1anchors.npz").open("xb") as f:
    np.savez(f, base=points, lm=face.L + uyai.EXTRA)
print("Her present head:", points.shape, flush=True)
