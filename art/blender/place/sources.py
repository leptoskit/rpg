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
    for record in library.values():
        for entry in reviewed(record):
            name = Path(entry["url"]).name
            fetch(out / "scans" / Path(name).stem / name, entry)


def woodland(out):
    trees = json.loads(MANIFEST.with_name("woodland.json").read_text())["trees"]
    for species, record in trees.items():
        for entry in reviewed(record):
            name = Path(entry["url"]).name
            # The glTF has relative references to the original JPEGs.
            folder = out / "sources" / species
            if name.endswith(".jpg"):
                folder /= "textures"
            fetch(folder / name, entry)


def reviewed(record):
    if record["licence"] != "CC0-1.0":
        raise ValueError("Unreviewed licence")
    return record["files"]


def fetch(path, entry):
    if not path.exists():
        path.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            saved = Path(tmp) / path.name
            subprocess.run(
                [
                    "curl",
                    "-q",
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--max-time",
                    "90",
                    "--max-filesize",
                    str(entry["bytes"]),
                    entry["url"],
                    "-o",
                    saved,
                ],
                check=True,
                timeout=95,
            )
            check(saved, entry)
            saved.rename(path)
    check(path, entry)


def check(file, entry):
    if file.stat().st_size != entry["bytes"] or hashlib.sha256(file.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError(f"Bad scan {file.name}")


def seal(out, files, shared, web):
    for package, enabled in (("shared", shared), ("web", web)):
        if not enabled:
            continue
        for pattern in ("*.glb", "*.json", "*.ktx2", "cycles_sky.exr"):
            files.extend(sorted((out / package).glob(pattern)))
    # Readers use the presence of the manifest as the signal to switch sets.
    pending = out / "locked.sha256.tmp"
    with pending.open("w") as manifest:
        for file in files:
            with file.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            manifest.write(f"{digest}  {file.relative_to(out).as_posix()}\n")
    pending.replace(out / "locked.sha256")
    print("Locked", len(files), "files")
