"""Restore Apollo 15 catalog files from Britannia or retrieve original inputs."""

import argparse
import csv
import hashlib
import os
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from airt import Mission

CATALOG = Mission(15).catalog / "trajectory"
ARCHIVE = Path(
    os.environ.get(
        "AIRT15_TRAJECTORY_ARCHIVE",
        "N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/Trajectory",
    )
)


def records(name):
    with (CATALOG / name).open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, delimiter="\t")


def verify(path, row):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    if path.stat().st_size != int(row["bytes"]) or digest.hexdigest() != row["sha256"]:
        raise ValueError(f"Size or SHA-256 mismatch for {row['file']} at {path}")


def restore(row, folder, source=None):
    name = row["file"]
    if not name or name in {".", ".."} or "/" in name or "\\" in name or ":" in name:
        raise ValueError(f"Invalid manifest filename {name!r}")
    target = folder / name
    if target.exists():
        verify(target, row)
        return 0
    folder.mkdir(parents=True, exist_ok=True)
    temp = NamedTemporaryFile(dir=folder, suffix=".partial", delete=False)
    path = Path(temp.name)
    try:
        with (
            temp,
            source.open("rb") if source else urlopen(row["url"], timeout=120) as stream,
        ):
            shutil.copyfileobj(stream, temp, length=1024 * 1024)
        verify(path, row)
        if target.exists():
            verify(target, row)
            return 0
        path.rename(target)
    finally:
        path.unlink(missing_ok=True)
    return 1


def files(download):
    for row in records("sources.tsv"):
        if row["file"].endswith((".bc", ".bsp", "_SV.csv")):
            yield row, CATALOG
    if not download:
        for row in records("generated.tsv"):
            yield row, CATALOG
    if download in ("flight", "all"):
        for row in records("archive.tsv"):
            if (
                download == "all"
                or row["file"] == "de440s.bsp"
                or row["file"].startswith("PSPG-00585_")
            ):
                yield row, ARCHIVE
    if download == "all":
        for row in records("previews.tsv"):
            yield row, ARCHIVE / "previews"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download",
        choices=("sources", "flight", "all"),
        help="Use public URLs instead of copying the ten files. See catalog/trajectory.md.",
    )
    args = parser.parse_args()
    if not args.download and not (ARCHIVE / "Catalog files").is_dir():
        parser.error(
            f"Cannot find {ARCHIVE / 'Catalog files'}. See catalog/trajectory.md."
        )
    if args.download in ("flight", "all") and not ARCHIVE.is_absolute():
        parser.error("Set AIRT15_TRAJECTORY_ARCHIVE to an absolute archive path.")
    count = added = 0
    for row, folder in files(args.download):
        source = None if args.download else ARCHIVE / "Catalog files" / row["file"]
        added += restore(row, folder, source)
        count += 1
    print(f"Verified {count} files, restored {added}.")


if __name__ == "__main__":
    main()
