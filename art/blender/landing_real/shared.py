"""Pack a Landing with Blender's image libraries."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import audit
from place import package

WIDTHS = {"spear_colour.ktx2": 512, "inland_colour.ktx2": 2048}


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :]
    output = Path(args[0])
    if "--reuse-terrain" not in args:
        package.pack(output)
    if "--shared" in args:
        package.build(output, "landing", audit.inspect, widths=WIDTHS)
