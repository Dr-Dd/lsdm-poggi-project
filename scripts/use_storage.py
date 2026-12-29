"""Chooses where the hands are read from and where the cluster stores its data.

The two choices are independent and are written to .env, which Docker Compose
reads. Nothing is copied or deleted: every storage folder is a separate lake,
with its own NameNode and catalog in Docker volumes named after the folder.

    python scripts/use_storage.py                                   show and check the current choice
    python scripts/use_storage.py --data D:/poker-fraud-lake/data   read the hands from there
    python scripts/use_storage.py --storage D:/poker-fraud-lake/storage
    python scripts/use_storage.py --data internal --storage internal
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"
IMAGE = "postgres:17.12-alpine"  # already used by compose.yaml
FOLDERS = ("datanode-1", "datanode-2", "datanode-3", "baseline-a", "baseline-b")
EXTERNAL = {
    "COMPOSE_PATH_SEPARATOR": ",",
    "COMPOSE_FILE": "compose.yaml,compose.external.yaml",
}


def read():
    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    return lines, dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def write(changes):
    """Replaces or adds the given variables; None removes one. Other lines stay."""
    lines, _ = read()
    kept = [line for line in lines if line.split("=", 1)[0] not in changes]
    kept = [line for line in kept if line]
    kept += [f"{name}={value}" for name, value in changes.items() if value is not None]
    ENV.write_text("".join(f"{line}\n" for line in kept), encoding="utf-8")


def visible(folder):
    """True if a container sees the same files as this computer.

    Docker shows an empty folder, with no error, when the drive was connected
    after Docker started or was disconnected for a moment.
    """
    command = ["docker", "run", "--rm", "-v", f"{folder}:/check:ro", "--entrypoint", "ls", IMAGE, "-A", "/check"]
    seen = subprocess.run(command, capture_output=True, text=True)
    return seen.returncode == 0 and set(seen.stdout.splitlines()) == {p.name for p in Path(folder).iterdir()}


def show():
    """Prints the current choice and stops with an error if a folder cannot be used."""
    _, env = read()
    print("hands read from: ", env.get("DATA_DIR", "../data (internal)"))
    print("data stored in:  ", env.get("STORAGE_DIR", "Docker volumes (internal)"))
    for folder in filter(None, (env.get("DATA_DIR"), env.get("STORAGE_DIR"))):
        if not Path(folder).is_dir():
            sys.exit(f"{folder} does not exist: is the drive connected?")
        if not visible(folder):
            sys.exit(f"Docker does not see {folder}: restart Docker Desktop and run this script again")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", metavar="FOLDER", help="folder with the hands, or 'internal'")
    parser.add_argument("--storage", metavar="FOLDER", help="folder for HDFS and the baselines, or 'internal'")
    args = parser.parse_args()

    if args.data or args.storage:
        running = subprocess.run(
            ["docker", "compose", "--profile", "baseline", "ps", "-q"], cwd=ROOT, capture_output=True, text=True
        )
        if running.returncode:
            sys.exit(f"cannot ask Docker what is running:\n{running.stderr}")
        if running.stdout.strip():
            sys.exit("the cluster is running: stop it with 'docker compose --profile baseline down' first")

    changes = {}
    if args.data == "internal":
        changes["DATA_DIR"] = None
    elif args.data:
        folder = Path(args.data).resolve()
        if not folder.is_dir():
            sys.exit(f"{folder} does not exist")
        changes["DATA_DIR"] = folder.as_posix()
    if args.storage == "internal":
        changes |= dict.fromkeys([*EXTERNAL, "COMPOSE_PROJECT_NAME", "STORAGE_DIR"])
    elif args.storage:
        folder = Path(args.storage).resolve()
        for name in FOLDERS:
            (folder / name).mkdir(parents=True, exist_ok=True)
        name = re.sub("[^a-z0-9]+", "-", folder.as_posix().lower()).strip("-")
        changes |= EXTERNAL | {"COMPOSE_PROJECT_NAME": f"pfl-{name}", "STORAGE_DIR": folder.as_posix()}
    if changes:
        write(changes)
    show()


if __name__ == "__main__":
    main()
