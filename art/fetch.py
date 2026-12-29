"""Downloads the outside files the art scripts read, and checks each one.

    python3 art/fetch.py FOLDER

What it fetches, from where and under which licence is in `art/sources.toml`.
A file whose SHA-256 differs is refused. Nothing that is fetched is run, and
each archive gets a folder of its own. Needs Python 3.11 or later.
"""

import argparse
import hashlib
import io
import pathlib
import tarfile
import tomllib
import urllib.request
import zipfile

LIST = pathlib.Path(__file__).with_name("sources.toml")


def files(name, data):
    """Every plain file in an archive, as its path and its bytes."""
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for entry in archive.infolist():
                if not entry.is_dir():
                    yield entry.filename, archive.read(entry)
        return
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for entry in archive:
            if entry.isfile():
                yield entry.name, archive.extractfile(entry).read()


def unpack(source, data, folder):
    count = 0
    for name, content in files(source["url"], data):
        parts = pathlib.PurePosixPath(name).parts[source.get("strip", 0) :]
        path = "/".join(parts)
        if not path.startswith(tuple(source.get("keep", [""]))):
            continue
        target = (folder / path).resolve()
        if not target.is_relative_to(folder.resolve()):
            raise SystemExit(f"{source['name']}: {name} points outside its folder")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description="Downloads the outside files the art scripts read.")
    parser.add_argument("folder", type=pathlib.Path)
    root = parser.parse_args().folder
    for source in tomllib.loads(LIST.read_text())["source"]:
        folder = root / source["folder"]
        done = folder / ".sha256"
        if done.is_file() and done.read_text() == source["sha256"]:
            print(f"have    {source['name']}")
            continue
        if folder.exists() and any(folder.iterdir()):
            raise SystemExit(f"{folder} holds something else. Move it away, or name another folder.")
        with urllib.request.urlopen(source["url"], timeout=60) as reply:
            data = reply.read()
        found = hashlib.sha256(data).hexdigest()
        if found != source["sha256"]:
            raise SystemExit(f"{source['name']}: SHA-256 is {found}, expected {source['sha256']}")
        count = unpack(source, data, folder)
        done.write_text(source["sha256"])
        print(f"fetched {source['name']}: {count} files, {source['licence']}, {source['author']}")


if __name__ == "__main__":
    main()
