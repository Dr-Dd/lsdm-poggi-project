"""Merges the small HandHQ files into files of about 120 MB, ready for HDFS.

HDFS stores and opens large files much faster than thousands of small ones. The
hands do not change: files of the same folder (site and stakes) are written one
after the other, with a blank line between hands.

    python scripts/pack_raw.py ../data/handhq ../data/packed [text in folder name]

For the reduced size, use "_100NLH" as the last argument.
"""

import sys
from pathlib import Path

TARGET = 120_000_000


def main():
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    wanted = sys.argv[3] if len(sys.argv) > 3 else ""
    files = written = 0
    for folder in sorted(d for d in source.iterdir() if d.is_dir() and wanted in d.name):
        name = "-".join((folder.name.split("-")[0], folder.name.split("_")[-2]))  # for example PS-100NLH
        out_dir = target / name
        if out_dir.exists():
            sys.exit(f"{out_dir} already exists: delete it to pack again")
        out_dir.mkdir(parents=True)
        out, size, part = None, TARGET, 0
        for path in sorted(folder.rglob("*.phhs")):
            if out is None or size >= TARGET:
                if out:
                    out.close()
                out = (out_dir / f"part-{part:03d}.phhs").open("wb")
                size, part = 0, part + 1
            content = path.read_bytes().strip() + b"\n\n"
            out.write(content)
            size += len(content)
            files += 1
        if out:
            out.close()
        written += part
        print(f"{name}: {part} files", flush=True)
    print(f"{files} files merged into {written}")


if __name__ == "__main__":
    main()
