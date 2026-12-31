"""Snap every guide and write traces.json: name -> [[x, y, strength], ...].

    python build.py <work> [name ...]

<work> is her folder outside Git, out/art/uyai-real/v2.
"""

import json
import sys
from pathlib import Path

import guides
import numpy as np
import snap

work = Path(sys.argv[1]).resolve()
ch = snap.channels(work.parents[1] / "targets/target_uyai_turnaround.png")
only = sys.argv[2:]
store = work / "trace/traces.json"
out = json.loads(store.read_text()) if store.exists() else {}
for name, g in guides.G.items():
    if only and not any(name.startswith(o) for o in only):
        continue
    if g["kind"] == "none":
        line = snap.thin(g["points"], 2.0)
        out[name] = np.c_[line, np.ones(len(line))].round(2).tolist()
        out["guide " + name] = [list(map(float, p)) for p in g["points"]]
        continue
    line, strength, off = snap.snap(
        ch[g["channel"]],
        g["points"],
        kind=g["kind"],
        reach=g["reach"],
        keep=g["keep"],
        closed=g["closed"],
    )
    out[name] = np.c_[line, strength].round(2).tolist()
    out["guide " + name] = [list(map(float, p)) for p in g["points"]]
    print(
        f"{name:26} n {len(line):3d} moved mean {abs(off).mean():.2f} max {abs(off).max():.2f} px, weak {int((strength < 0.25).sum())}"
    )
store.write_text(json.dumps(out))
