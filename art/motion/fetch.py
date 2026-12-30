"""Download the pinned captures: `python art/motion/fetch.py [--out out/motion/raw]`.

A file inside a large zip is read with range requests, so nothing else comes along.
A RAR has to come whole, and `unar` takes the file out of it.
"""

import argparse
import hashlib
import struct
import subprocess
import tomllib
import urllib.request
import zlib
from pathlib import Path


def get(url, start=None, size=None):
    headers = {"User-Agent": "python"}
    if start is not None:
        headers["Range"] = f"bytes={start}-{start + size - 1}"
    with urllib.request.urlopen(
        urllib.request.Request(url, headers=headers), timeout=90
    ) as answer:
        if start is not None and answer.status != 206:
            raise ValueError(f"{url} does not serve parts of a file")
        return answer.read()


def member(url, offset, size):
    """One deflated file of a zip, by the place of its header and its packed size."""
    head = get(url, offset, 30)
    if head[:4] != b"PK\3\4":
        raise ValueError(f"No file starts at {offset} in {url}")
    name, extra = struct.unpack_from("<HH", head, 26)
    return zlib.decompress(get(url, offset + 30 + name + extra, size), -15)


def unpacked(source, out, name):
    """One file of a RAR archive, which is downloaded once and checked."""
    archive = out / source["rar"]
    if not archive.exists():
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes(get(source["url"]))
    if hashlib.sha256(archive.read_bytes()).hexdigest() != source["sha256"]:
        raise ValueError(f"{archive} is not the archive we pinned")
    inside = str(name.relative_to(archive.parent))
    subprocess.run(
        ["unar", "-quiet", "-force-overwrite", "-no-directory"]
        + ["-output-directory", str(archive.parent), str(archive), inside],
        check=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("out/motion/raw"))
    args = parser.parse_args()
    pins = tomllib.loads(Path(__file__).with_name("sources.toml").read_text())
    for source in pins["source"]:
        for file in source["file"]:
            path = args.out / file["path"]
            if not path.exists() and "rar" in source:
                unpacked(source, args.out, path)
            elif not path.exists():
                if "offset" in file:
                    data = member(source["url"], file["offset"], file["packed"])
                else:
                    data = get(source["url"] + file["from"])
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            if hashlib.sha256(path.read_bytes()).hexdigest() != file["sha256"]:
                raise ValueError(f"{path} is not the file we pinned")
            print("ok", path)


if __name__ == "__main__":
    main()
