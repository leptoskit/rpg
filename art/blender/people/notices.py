"""Verify the published inputs and carry notices next to every derived asset."""

import hashlib
import shutil
import tomllib
from pathlib import Path


def copy(art, out):
    root = Path(__file__).parent
    assets = tomllib.loads((root / "sources.toml").read_text())["asset"]
    for source in assets:
        with (art / source["path"]).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != source["sha256"]:
                raise ValueError(f"Unexpected source bytes in {source['path']}")
    for licence in ("ICT-LICENSE.txt", "MHR-LICENSE.txt"):
        shutil.copy(root.parents[2] / "assets/notices" / licence, out)
    shutil.copy(root / "sources.toml", out)
    (out / "CREDITS.txt").write_text("\n".join(a["credit"] for a in assets) + "\n")
