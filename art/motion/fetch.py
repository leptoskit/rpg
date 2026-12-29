"""Download the pinned captures: `python art/motion/fetch.py [--out out/motion/raw]`.

A file inside a large zip is read with range requests, so nothing else comes along.
"""

import argparse
import hashlib
import struct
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("out/motion/raw"))
    args = parser.parse_args()
    pins = tomllib.loads(Path(__file__).with_name("sources.toml").read_text())
    for source in pins["source"]:
        for file in source["file"]:
            path = args.out / file["path"]
            if not path.exists():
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
