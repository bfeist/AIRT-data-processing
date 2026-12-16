# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4>=4.12,<5", "httpx>=0.28,<1", "openpyxl>=3.1,<4"]
# ///
"""Build a mission bibliography from NASA curation, ADS and previous releases."""

import argparse
import csv
import hashlib
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx
from bs4 import BeautifulSoup
from refresh_apollo17 import (
    ROOT,
    Curator,
    ads_papers,
    ads_token,
    fetch_ads,
    nasa_papers,
    save,
)

HEADER = "Bibcode|Year|Title|Authors|Publication|Volume|Issue|Page|Abstract|DOI|Samples"
ARCHIVES = (
    ROOT / "MISSION_DATA/11/scripts/papers/ads_papers",
    ROOT / "MISSION_DATA/17/Processing_Scripts/papers/ads_papers",
)
PREFIX = {11: "10", 12: "12", 14: "14", 15: "15", 16: "6", 17: "7"}


def specimens(path, mission):
    with path.open(encoding="utf-8-sig", newline="") as source:
        numbers = [row["sample"] for row in csv.DictReader(source, delimiter="\t")]
    if (
        not numbers
        or len(set(numbers)) != len(numbers)
        or any(
            not n.startswith(PREFIX[mission]) or not re.fullmatch(r"\d{5}", n)
            for n in numbers
        )
    ):
        raise ValueError(f"Check Apollo {mission} sample IDs in {path}")
    return sorted(numbers)


def archived_papers(numbers, archives=ARCHIVES):
    """Keep explicit specimen mentions in cross-mission ADS abstracts."""
    available = set(numbers)
    matches = defaultdict(dict)
    for folder in archives:
        for path in sorted(folder.glob("*.csv")):
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                if not line.strip():
                    continue
                row = line.split("|")
                if len(row) != 10 or not row[0]:
                    raise ValueError(f"Invalid archived ADS row in {path}")
                ids = available.intersection(re.findall(r"\b\d{5}\b", row[8]))
                if path.stem in available:
                    ids.add(path.stem)
                row[8] = ""  # Never publish abstracts.
                for number in ids:
                    matches[number][row[0]] = row
    return matches


class Bibliography:
    def __init__(self):
        self.papers = []
        self.codes = {}
        self.titles = {}

    def add(self, fields, ids, baseline=False):
        if not baseline and ("<" in fields[2] or "&" in fields[2]):
            fields[2] = BeautifulSoup(fields[2], "html.parser").get_text()
        code, year, title = fields[:3]
        if (
            len(fields) != 10
            or not ids
            or not title
            or not re.fullmatch(r"\d{4}", year)
            or any(re.search(r"[|\r\n]", field) for field in fields)
        ):
            raise ValueError(f"Invalid publication {fields[:3]} for {ids}")
        key = (year, " ".join(title.casefold().split()))
        match = self.codes.get(code) or self.titles.get(key)
        # Same title and year can refer to different conference proceedings.
        if baseline or not match or (code and match[0][0] not in ("", code)):
            match = (fields.copy(), set())
            self.papers.append(match)
        else:
            for i, value in enumerate(fields):
                if value and not match[0][i]:
                    match[0][i] = value
        match[1].update(ids)
        if code:
            self.codes[code] = match
        self.titles.setdefault(key, match)

    def read(self, path):
        if not path.exists():
            return
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        if not lines or lines[0] != HEADER:
            raise ValueError(f"Unexpected paper index header in {path}")
        for line in lines[1:]:
            row = line.split("|")
            self.add(row[:10], re.findall(r"\b\d{5}\b", row[10]), baseline=True)

    def export(self):
        rows = [HEADER]
        for fields, ids in sorted(self.papers, key=lambda p: p[0][1], reverse=True):
            rows.append("|".join([*fields, "; ".join(sorted(ids)), ""]))
        return "\n".join(rows) + "\n"


def download(curator, numbers):
    def fetch(number):
        data = curator.fetch(
            f"papers/{number}.xlsx",
            f"references/search_results.cfm?type=xcel&samplename={number}",
        )
        if not data.startswith(b"PK") and (
            b"No references found" not in data
            or f"Sample: {number}<".encode() not in data
        ):
            raise ValueError(f"Unexpected NASA response for {number}")

    with ThreadPoolExecutor(max_workers=3) as pool:
        for i, _ in enumerate(pool.map(fetch, numbers), 1):
            if i % 50 == 0 or i == len(numbers):
                print(f"NASA searches {i}/{len(numbers)}", flush=True)


def generate(index, run, numbers, archives=ARCHIVES):
    archive = archived_papers(numbers, archives)
    papers = Bibliography()
    papers.read(index / "paperData.csv")
    evidence = [
        "sample\tnasa_rows\tnasa_sha256\tarchived_ads\tlive_ads_rows\tads_sha256"
    ]
    count = 0
    for number in numbers:
        workbook = run / "papers" / f"{number}.xlsx"
        nasa = list(nasa_papers(workbook, expected_sample=number))
        for row in nasa:
            papers.add(row, [number])
        for row in archive[number].values():
            papers.add(row, [number])
        ads = run / "ads" / f"{number}.json"
        live_count, ads_hash = "pending", ""
        if ads.exists():
            live = list(ads_papers(ads))
            for row in live:
                papers.add(row, [number])
            count += 1
            live_count = str(len(live))
            ads_hash = hashlib.sha256(ads.read_bytes()).hexdigest()
        nasa_hash = hashlib.sha256(workbook.read_bytes()).hexdigest()
        codes = ";".join(sorted(archive[number]))
        evidence.append(
            f"{number}\t{len(nasa)}\t{nasa_hash}\t{codes}\t{live_count}\t{ads_hash}"
        )
    print(f"ADS searches {count}/{len(numbers)}. Publications {len(papers.papers)}.")
    return papers.export(), "\n".join(evidence) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mission", type=int, choices=PREFIX)
    parser.add_argument(
        "--specimens", type=Path, help="Override the mission specimens.tsv"
    )
    parser.add_argument("--indexes", type=Path, help="Local AiRT2 indexes directory")
    parser.add_argument("--run", type=Path, help="Reuse an existing run directory")
    parser.add_argument(
        "--offline", action="store_true", help="Read only cached responses"
    )
    parser.add_argument(
        "--publish", action="store_true", help="Apply to local checkouts"
    )
    args = parser.parse_args()
    if args.offline and not args.run:
        parser.error("--offline requires --run")
    mission = str(args.mission)
    catalog = ROOT / "MISSION_DATA" / mission / "catalog/samples"
    index = args.indexes or ROOT.parent / "AiRT2/public" / mission / "indexes"
    run = args.run or ROOT / ".local/samples" / mission / "papers" / datetime.now(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%SZ")
    if (
        run / "indexes"
    ).resolve() == index.resolve() or run.resolve() == catalog.resolve():
        parser.error("Use a separate staging directory")
    print(f"Run directory: {run}", flush=True)
    numbers = specimens(args.specimens or catalog / "specimens.tsv", args.mission)
    with httpx.Client(timeout=45) as client:
        download(Curator(client, run, args.offline), numbers)
        if not args.offline:
            token = ads_token()
            if token:
                fetch_ads(client, token, run / "ads", numbers, lunar_only=True)
            else:
                print(
                    "ADS_API_TOKEN unavailable. Using cached and archived ADS results."
                )
    output, evidence = generate(index, run, numbers)
    save(run / "indexes/paperData.csv", output)
    save(run / "publications.tsv", evidence)
    if args.publish:
        save(index / "paperData.csv", output)
        save(catalog / "publications.tsv", evidence)


if __name__ == "__main__":
    main()
