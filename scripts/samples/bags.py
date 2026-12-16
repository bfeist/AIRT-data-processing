"""Validate reviewed sampling events and write AiRT2's six-column geology index."""

import argparse
import csv
import re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GET = re.compile(r"\d{3}:[0-5]\d:[0-5]\d")


def documented_bag(value):
    """SCB 3 196, SCB3/ 196 and SCB 3 DB 196 all identify documented bag 196."""
    match = re.fullmatch(
        r"(?:SCB\s*\d+(?:\s*/\s*|\s+)(?:DB\s*)?|DB\s*)([0-9]+[A-Z]?)",
        value.strip().upper(),
    )
    return match[1] if match else None


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def check_phrase(event, utterances):
    time = event["get"]
    speaker = event["speaker"]
    phrase = event["phrase"]
    if not GET.fullmatch(time) or not speaker or not phrase or phrase != phrase.strip():
        raise ValueError(f"Incomplete event at {time!r}: {phrase!r}")
    # AiRT2 matches the literal phrase across every speaker at this GET.
    matches = [
        actor
        for actor, line in utterances[time.replace(":", "")]
        for _ in range(line.count(phrase))
    ]
    if matches != [speaker]:
        raise ValueError(f"{time} {speaker} {phrase!r}: found {matches}")


def build(events, specimens, transcript, corrections=()):
    utterances = defaultdict(list)
    for time, actor, line, *_ in transcript:
        utterances[time].append((actor, line))
    inventory = {}
    bags = {}
    aliases = {}
    for row in specimens:
        sample = row["sample"]
        if not re.fullmatch(r"[0-9]{5}", sample) or sample in inventory:
            raise ValueError(f"Invalid or duplicate sample {sample!r}")
        inventory[sample] = row
        bags[sample] = documented_bag(row["bag"])
    for correction in corrections:
        sample = correction["sample"]
        if (
            inventory[sample]["bag"] != correction["reported"]
            or not correction["evidence"]
        ):
            raise ValueError(f"Recheck changed source for {sample}")
        bags[sample] = documented_bag(correction["reviewed"])
        if parent := correction.get("alias_of"):
            aliases[sample] = parent
    lines = []
    seen = set()
    counts = Counter()
    for event in events:
        basis, time = event["basis"], event["get"]
        kind, container = event["kind"], event["container"]
        ids = event["samples"].split()
        if not ids or not event["source"] or not event["evidence"]:
            raise ValueError(f"Incomplete evidence for {ids}")
        if basis in ("call", "activity"):
            check_phrase(event, utterances)
            if not container or not kind:
                raise ValueError(f"Missing container for {ids}")
        elif basis not in ("residue", "uncertain", "unassigned") or any(
            (time, event["phrase"], event["speaker"])
        ):
            raise ValueError(f"Invalid timing basis for {ids}")
        total = Decimal(0)
        for sample in ids:
            if sample in seen or sample not in inventory:
                raise ValueError(f"Duplicate or missing sample {sample}")
            seen.add(sample)
            if sample in aliases and (
                aliases[sample] not in ids or Decimal(inventory[sample]["grams"]) != 0
            ):
                raise ValueError(
                    f"Review historical fragment {sample} before summing mass"
                )
            if bags[sample] != (container if kind == "DB" else None):
                raise ValueError(f"{sample}: recheck documented bag {bags[sample]}")
            if container.startswith("SCB ") and container.replace(" ", "") != (
                inventory[sample]["bag"].upper().replace(" ", "")
            ):
                raise ValueError(f"{sample}: recheck collection bag {container}")
            if basis == "unassigned" and (
                inventory[sample]["bag"] or inventory[sample]["station"]
            ):
                raise ValueError(f"Review new location or bag for {sample}")
            total += Decimal(inventory[sample]["grams"])
        counts[basis] += len(ids)
        if basis == "unassigned":
            continue  # Traverse lists inventory-only numbers under the fallback stop.
        weight = format(total.normalize(), "f")
        match = event["phrase"] if basis == "call" else ""
        fields = [time, kind, container, match, weight, "`".join(ids)]
        if any(re.search(r"[|\r\n]", field) for field in fields):
            raise ValueError(f"Invalid CSV field at {time}")
        lines.append("|".join(fields))
    if not lines or seen != inventory.keys():
        raise ValueError(
            f"Review missing event assignments: {sorted(inventory.keys() - seen)}"
        )
    return "\n".join(lines) + "\n", counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mission", type=int)
    parser.add_argument("--samples", type=Path, help="specimens.tsv")
    parser.add_argument("--transcript", type=Path, help="utteranceData.csv")
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument("--output", type=Path, help="staged geoData.csv")
    destination.add_argument(
        "--publish", action="store_true", help="write local AiRT2 index"
    )
    args = parser.parse_args()
    mission = str(args.mission)
    base = ROOT / "MISSION_DATA" / mission / "catalog" / "samples"
    indexes = ROOT.parent / "AiRT2" / "public" / mission / "indexes"
    target = args.output or ROOT / ".local" / "samples" / mission / "geoData.csv"
    if args.publish:
        target = indexes / "geoData.csv"
    corrections = base / "bag_corrections.tsv"
    with (args.transcript or indexes / "utteranceData.csv").open(
        encoding="utf-8-sig"
    ) as stream:
        output, counts = build(
            table(base / "events.tsv"),
            table(args.samples or base / "specimens.tsv"),
            (line.rstrip("\r\n").split("|") for line in stream if line.strip()),
            table(corrections) if corrections.exists() else (),
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() or target.read_bytes() != output.encode("utf-8"):
        target.write_text(output, encoding="utf-8", newline="\n")
    print(f"{target}: {dict(counts)}")


if __name__ == "__main__":
    main()
