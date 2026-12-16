"""Stage or apply a reviewed mission's sample indexes across both local checkouts."""

import argparse
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mission", choices=["11", "12", "14", "15", "16", "17"])
    parser.add_argument(
        "--run", help="Run name shared by the catalog and papers caches"
    )
    parser.add_argument("--indexes", type=Path, help="Override local AiRT2 indexes")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--publish", action="store_true", help="Apply after validation")
    args = parser.parse_args()
    if args.offline and not args.run:
        parser.error("--offline requires a named --run")
    mission = args.mission
    run = args.run or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", run):
        parser.error("Use a run name without path separators")
    base = ROOT / ".local/samples" / mission
    catalog = base / "catalog" / run
    papers = base / "papers" / run
    editorial = ROOT / "MISSION_DATA" / mission / "catalog/samples"
    indexes = args.indexes or ROOT.parent / "AiRT2/public" / mission / "indexes"
    guide = editorial / "guide.json"
    transcript = indexes / "utteranceData.csv"
    for path in [guide, editorial / "events.tsv", transcript]:
        if not path.is_file():
            parser.error(
                f"Missing {path}. Use the separate catalog command for a new mission."
            )
    stops = json.loads(guide.read_bytes())["stops"]
    if not any(stop["key"] == "other" for stop in stops):
        parser.error("Guide needs a fallback stop")
    print(f"Sample refresh run {run}", flush=True)
    common = [mission, "--indexes", indexes]
    online = ["--offline"] if args.offline else []
    specimens = catalog / "catalog/specimens.tsv"
    stage = catalog / "indexes"
    subprocess.run(
        [
            "uv",
            "run",
            "--script",
            HERE / "refresh_catalog.py",
            *common,
            "--run",
            catalog,
            "--check-links",
            *online,
        ],
        check=True,
    )
    subprocess.run(
        [
            "uv",
            "run",
            "python",
            HERE / "bags.py",
            mission,
            "--samples",
            specimens,
            "--transcript",
            transcript,
            "--output",
            stage / "geoData.csv",
        ],
        check=True,
    )
    subprocess.run(
        [
            "uv",
            "run",
            "--script",
            HERE / "refresh_papers.py",
            *common,
            "--specimens",
            specimens,
            "--run",
            papers,
            *online,
        ],
        check=True,
    )
    # Use only the expected outputs, never arbitrary files from a resumed cache.
    records = json.loads((stage / "geoSampleMetadata.json").read_bytes())
    outputs = {
        "catalog/publications.tsv": papers / "publications.tsv",
        "indexes/paperData.csv": papers / "indexes/paperData.csv",
        "indexes/geoSampleGuide.json": guide,
    }
    for name in (
        "mission.json",
        "specimens.tsv",
        "curation_pages.tsv",
        "link_checks.tsv",
    ):
        outputs[f"catalog/{name}"] = catalog / "catalog" / name
    for name in (
        "geoData.csv",
        "geoSampleInventory.csv",
        "geoSampleMetadata.json",
        "geoCompendiumData.csv",
    ):
        outputs[f"indexes/{name}"] = stage / name
    for number, row in records.items():
        if row["HASPHOTOS"]:
            name = f"geosampledetails/{number}.csv"
            outputs[f"indexes/{name}"] = stage / name

    changes = {}
    for key, source in outputs.items():
        folder, name = key.split("/", 1)
        dest = (editorial if folder == "catalog" else indexes) / name
        data = source.read_bytes()
        if not data or b"\r" in data:
            raise ValueError(f"Empty output or non-LF line endings in {source}")
        if not dest.is_file() or dest.read_bytes() != data:
            changes[key] = (dest, data)
    report = catalog / "sample_changes.json"
    report.write_bytes((json.dumps(list(changes), indent=2) + "\n").encode())
    print(f"{len(outputs)} files checked, {len(changes)} changes. Review {report}")
    if args.publish:
        for dest, data in changes.values():
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(data)


if __name__ == "__main__":
    main()
