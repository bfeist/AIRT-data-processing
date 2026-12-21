"""Publish the Apollo 15 photo master to AiRT2's pipe-split photoData.csv."""

import argparse
import csv
import hashlib
from pathlib import Path

from _mission import APOLLO, END, FLIGHT_END, START
from airt import photos
from airt.photos import FIELDS as FIELDS

DATA = APOLLO.data
PUBLIC = APOLLO.public / "indexes"
SUPPORTING = DATA / "catalog/supporting_photos.tsv"


def render(master, inventory, include_estimates=False):
    return photos.render(master, inventory, include_estimates, flight_end=FLIGHT_END)


def verify_media(folder):
    """Check the original files selected for Photography, including exact case."""
    names = {path.name for path in folder.iterdir()}
    expected = {}
    with SUPPORTING.open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            name = row["filename"]
            expected[name] = row["sha256"]
            if row["original_sha256"] != row["sha256"]:
                raise ValueError(f"Unexplained change from source for {name}")
    for name, digest in expected.items():
        if name not in names or hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Missing or changed supporting image {name}")
    print(f"{len(expected)} supporting files verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--indexes", type=Path, default=PUBLIC)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--include-estimates", action="store_true")
    selection.add_argument("--keep-flight", action="store_true",
                           help="Refresh supporting images using the current AiRT2 flight rows")
    parser.add_argument("--check", action="store_true", help="Validate without publishing")
    parser.add_argument("--verify-media", action="store_true", help="Check staged supporting files")
    args = parser.parse_args()
    if args.keep_flight:
        output = (PUBLIC / "photoData.csv").read_text(encoding="utf8")
        if not any(line.split("|")[2] for line in output.splitlines()):
            parser.error("No existing flight rows to preserve.")
    else:
        output = render(DATA / "A15_photos.csv", DATA / "catalog/flight_photos.tsv", args.include_estimates)
    combined = photos.merge_supporting(output, SUPPORTING, start=START, end=END)
    if args.verify_media:
        verify_media(APOLLO.media / "images/supporting")
    print(f"{len(combined.splitlines())} selected photos")
    if args.check:
        return
    if not output:
        parser.error("No selected flight photos. Leaving index untouched.")
    photos.publish(combined, args.indexes)


if __name__ == "__main__":
    main()
