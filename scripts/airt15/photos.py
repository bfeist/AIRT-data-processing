"""Publish the Apollo 15 photo master to AiRT2's pipe-split photoData.csv."""

import argparse
import csv
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "MISSION_DATA/15"
PUBLIC = ROOT.parent / "AiRT2/public/15/indexes"
FIELDS = "GET_taken photo_id status earliest_GET latest_GET description credit journal_GET source notes".split()


def render(master, inventory, include_estimates=False):
    with inventory.open(encoding="utf-8-sig", newline="") as file:
        photos = {r["photo_id"]: r["source_file"] for r in csv.DictReader(file, delimiter="\t")
                  if r["kind"] == "flight"}
    seen = set()
    entries = []
    with master.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter="|", strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError(f"Expected header {'|'.join(FIELDS)}")
        for row in reader:
            where = f"{master}:{reader.line_num}"
            if None in row or None in row.values():
                raise ValueError(f"{where}: wrong field count")
            key = row["photo_id"]
            if key not in photos or key in seen:
                raise ValueError(f"{where}: unknown or duplicate photo {key}")
            seen.add(key)
            status = row["status"]
            get = row["GET_taken"]
            if status not in {"open", "estimate", "ready", "skip"}:
                raise ValueError(f"{where}: invalid status {status}")
            if status in {"estimate", "ready"} and not get:
                raise ValueError(f"{where}: missing GET_taken")
            times = [t for t in (row["earliest_GET"], get, row["latest_GET"]) if t]
            for t in times + [row["journal_GET"]]:
                if t and not re.fullmatch(r"[0-9]{3}:[0-5][0-9]:[0-5][0-9]", t):
                    raise ValueError(f"{where}: invalid GET {t}")
            if times != sorted(times) or any(t > "295:11:53" for t in times):
                raise ValueError(f"{where}: outside flight or inconsistent bounds")
            if any(c in row[field] for field in ("description", "credit") for c in "|\r\n"):
                raise ValueError(f"{where}: unsafe delimiter in public text")
            if status == "ready" or (include_estimates and status == "estimate"):
                caption = row["description"]
                if status == "estimate":
                    caption = f"[Estimated time] {caption}".rstrip()
                entries.append((get.replace(":", ""), key, photos[key], "", caption, row["credit"]))
    missing = photos.keys() - seen
    if missing:
        raise ValueError(f"Missing {len(missing)} photos including {min(missing)}")
    # Keep simultaneous frames together in stable photo ID order.
    return "".join("|".join(entry) + "\n" for entry in sorted(entries))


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
    dest = args.indexes / "photoData.csv"
    temp = dest.with_suffix(".csv.tmp")
    temp.write_bytes(output.encode("utf-8"))
    temp.replace(dest)
    print(dest)


if __name__ == "__main__":
    main()
