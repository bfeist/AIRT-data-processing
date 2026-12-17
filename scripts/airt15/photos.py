"""Publish the Apollo 15 photo master to AiRT2's pipe-split photoData.csv."""

import argparse
from pathlib import Path

from _mission import APOLLO, FLIGHT_END
from airt import photos
from airt.photos import FIELDS as FIELDS

DATA = APOLLO.data
PUBLIC = APOLLO.public / "indexes"


def render(master, inventory, include_estimates=False):
    return photos.render(master, inventory, include_estimates, flight_end=FLIGHT_END)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--indexes", type=Path, default=PUBLIC)
    parser.add_argument("--include-estimates", action="store_true")
    parser.add_argument("--check", action="store_true", help="Validate without publishing")
    args = parser.parse_args()
    output = render(DATA / "A15_photos.csv", DATA / "catalog/flight_photos.tsv", args.include_estimates)
    print(f"{len(output.splitlines())} selected photos")
    if args.check:
        return
    if not output:
        parser.error("No selected photos. Leaving index untouched.")
    photos.publish(output, args.indexes)


if __name__ == "__main__":
    main()
