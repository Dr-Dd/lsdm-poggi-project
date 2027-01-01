"""Downloads the HandHQ hands of the PHH dataset, without the rest of the archive.

The dataset is a single 13.9 GB 7z archive, but the HandHQ files are all in its
last blocks (1.9 GB). This script reads the index of the archive, downloads only
those blocks and extracts the HandHQ files, checking the CRC of each one.
It can be interrupted and started again: blocks already extracted are skipped.

    pip install py7zr
    python scripts/fetch_handhq.py ../data
"""

import io
import lzma
import sys
import time
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import py7zr

URL = "https://zenodo.org/api/records/24632964/files/data.7z/content"
SIZE = 13_924_073_951
PREFIX = "data/handhq/"
LZMA2 = b"\x21"
CHUNK = 1 << 20


def request(start, end):
    r = urllib.request.Request(URL, headers={"Range": f"bytes={start}-{end - 1}", "User-Agent": "python"})
    response = urllib.request.urlopen(r, timeout=60)
    if response.status != 206:
        raise OSError(f"the server ignored the range (status {response.status})")
    return response


class Remote(io.RawIOBase):
    """The remote archive as a seekable file, for reading the index."""

    pos = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, offset, whence=0):
        self.pos = {0: 0, 1: self.pos, 2: SIZE}[whence] + offset
        return self.pos

    def tell(self):
        return self.pos

    def readinto(self, buffer):
        end = min(self.pos + len(buffer), SIZE)
        if end <= self.pos:
            return 0
        data = request(self.pos, end).read()
        buffer[: len(data)] = data
        self.pos += len(data)
        return len(data)


def handhq_blocks():
    """Yields (number, start, packed size, filter, [(name, size, crc), ...])."""
    archive = py7zr.SevenZipFile(io.BufferedReader(Remote(), CHUNK))
    streams = archive.header.main_streams
    if not (streams and streams.packinfo and streams.unpackinfo and streams.substreamsinfo):
        raise ValueError("the archive has no index of its blocks")
    info = streams.substreamsinfo
    if info.num_unpackstreams_folders is None or info.unpacksizes is None:
        raise ValueError("the archive has no index of its files")
    names = [f.filename for f in archive.files if not f.is_directory and not f.emptystream]
    start, first = 32 + streams.packinfo.packpos, 0
    for number, folder in enumerate(streams.unpackinfo.folders):
        packed = streams.packinfo.packsizes[number]
        last = first + info.num_unpackstreams_folders[number]
        files = list(zip(names[first:last], info.unpacksizes[first:last], info.digests[first:last]))
        if any(name.startswith(PREFIX) for name, _, _ in files):
            (coder,) = folder.coders
            if coder["method"] != LZMA2:
                raise ValueError("unexpected compression method")
            bits = coder["properties"][0]
            dictionary = (2 | bits & 1) << (bits // 2 + 11)
            yield number, start, packed, {"id": lzma.FILTER_LZMA2, "dict_size": dictionary}, files
        start, first = start + packed, last


def download(start, packed, path):
    """Downloads one block, continuing a partial file."""
    failures = 0
    while (have := path.stat().st_size if path.exists() else 0) < packed:
        try:
            with request(start + have, start + packed) as response, path.open("ab") as out:
                while chunk := response.read(CHUNK):
                    out.write(chunk)
                    failures = 0
        except OSError as error:
            failures += 1
            if failures > 10:
                raise
            print(f"{path.name}: {error}, trying again", flush=True)
            time.sleep(5)


def extract(path, filters, files, target):
    """Writes the HandHQ files of one block and returns how many there are."""
    decoder = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[filters])
    written = 0
    with path.open("rb") as source:

        def pieces(size):
            while size:
                data = b"" if decoder.needs_input else decoder.decompress(b"", min(size, CHUNK))
                if not data:
                    data = decoder.decompress(source.read(CHUNK), min(size, CHUNK))
                size -= len(data)
                yield data

        for name, size, crc in files:
            if not name.startswith(PREFIX):
                for _ in pieces(size):
                    pass
                continue
            content = b"".join(pieces(size))
            if zlib.crc32(content) != crc:
                raise ValueError(f"wrong CRC: {name}")
            out = target / name.removeprefix("data/")
            if not out.resolve().is_relative_to(target.resolve()):
                raise ValueError(f"unsafe path: {name}")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(content)
            written += 1
    return written


def process(block, target):
    number, start, packed, filters, files = block
    done = target / f"block-{number}.done"
    if done.exists():
        return
    path = target / f"block-{number}.part"
    download(start, packed, path)
    print(f"block {number}: downloaded {packed / 1e6:.0f} MB, extracting", flush=True)
    count = extract(path, filters, files, target)
    path.unlink()
    done.touch()
    print(f"block {number}: {count} files, all CRCs correct", flush=True)


def main():
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    blocks = sorted(handhq_blocks(), key=lambda block: block[2])  # smallest first
    total = sum(name.startswith(PREFIX) for block in blocks for name, _, _ in block[4])
    print(f"{len(blocks)} blocks, {sum(b[2] for b in blocks) / 1e9:.2f} GB to download, {total} files", flush=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda block: process(block, target), blocks))
    print("done", flush=True)


if __name__ == "__main__":
    main()
