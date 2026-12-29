"""Fetch only pinned scans. Seal only deliverables."""

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[3] / "assets/landing-scans.json"


def scans(out, *, bank=()):
    manifest = json.loads(MANIFEST.read_text())
    library = manifest["scans"]
    for key in bank:
        library[key] = manifest["bank"][key]
    root = out / "scans"
    root.mkdir(parents=True, exist_ok=True)
    for record in library.values():
        if record["licence"] != "CC0-1.0":
            raise ValueError("Unreviewed licence")
        for entry in record["files"]:
            url = entry["url"]
            name = Path(url).name
            folder = root / Path(name).stem
            if not folder.exists():
                with tempfile.TemporaryDirectory(dir=root) as tmp:
                    saved = Path(tmp) / name
                    subprocess.run(
                        [
                            "curl",
                            "--fail",
                            "--silent",
                            "--show-error",
                            "--max-time",
                            "90",
                            "--max-filesize",
                            str(entry["bytes"]),
                            url,
                            "-o",
                            saved,
                        ],
                        check=True,
                        timeout=95,
                    )
                    check(saved, entry)
                    folder.mkdir()
                    saved.rename(folder / name)
            check(folder / name, entry)


def check(file, entry):
    if file.stat().st_size != entry["bytes"] or hashlib.sha256(file.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError(f"Bad scan {file.name}")


def seal(out, files, shared, web):
    for package, enabled in (("shared", shared), ("web", web)):
        if not enabled:
            continue
        for pattern in ("*.glb", "*.json", "*.ktx2", "cycles_sky.exr"):
            files.extend(sorted((out / package).glob(pattern)))
    with (out / "locked.sha256").open("w") as manifest:
        for file in files:
            with file.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            manifest.write(f"{digest}  {file.relative_to(out).as_posix()}\n")
    print("Locked", len(files), "files")
