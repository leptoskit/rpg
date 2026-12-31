"""Seal the level 0 that dressed.py built, and write its skin pack beside it.

    PATH=<ktx tools>/bin:$PATH blender -b -t 4 --factory-startup --python-exit-code 1 -P pack.py -- <built folder>

<built folder> holds uyai_L0.glb with PNG maps and its notices. This writes
<built folder>/sealed, the same model with block-compressed maps under a
SHA256SUMS, and <built folder>/scatter, the pack the game loads, by the same
two steps as her first head: art/gpu_textures.py, then skin_pack.convert.
Both folders must be absent.
"""

import hashlib
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2])]
sys.dont_write_bytecode = True
import gpu_textures
import skin_pack

# Where her ears leave her head, in metres from the middle. The band that is
# 0.065 on her first head lies here on the second.
EAR = 0.059


def main():
    built = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    sealed = built / "sealed"
    sealed.mkdir()
    twin = built / "uyai_L0.glb"
    sys.argv = ["gpu_textures", "--", str(twin), str(sealed / twin.name)]
    gpu_textures.main()
    for path in (*built.glob("*.txt"), built / "sources.toml"):
        shutil.copyfile(path, sealed / path.name)
    (sealed / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
            for p in sorted(sealed.iterdir())
        )
    )
    skin_pack.convert(sealed, twin, built / "scatter", EAR)
    print("Pack", built / "scatter", flush=True)


if __name__ == "__main__":
    main()
