# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4>=4.12,<5", "httpx>=0.28,<1", "openpyxl>=3.1,<4"]
# ///
"""Stage NASA Lunar API records, photographs and documents by Apollo mission."""

import argparse
import csv
import hashlib
import io
import json
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx
from refresh_apollo17 import NASA, ROOT, Curator, save

API = "https://curator.jsc.nasa.gov/rest/lunarapi/samples/"
FIELDS = {
    "sample": "GENERIC",
    "station": "STATION",
    "landmark": "LANDMARK",
    "bag": "BAGNUMBER",
    "grams": "ORIGINALWEIGHT",
    "material": "SAMPLETYPE",
    "subtype": "SAMPLESUBTYPE",
    "description": "GENERICDESCRIPTION",
}


def parse_mission(content, mission):
    """The API also lists residue and unclassified entries absent from search."""
    rows = {}
    for record in json.loads(content):
        number = record["GENERIC"]
        if (
            not re.fullmatch(r"[0-9]{5}", number)
            or record["MISSION"] != f"Apollo {mission}"
            or number in rows
            or not record["SAMPLETYPE"]
            or not isinstance(record["ORIGINALWEIGHT"], (int, float))
            or record["ORIGINALWEIGHT"] < 0
        ):
            raise ValueError(f"Unexpected Apollo {mission} specimen: {number}")
        rows[number] = record
    if not rows:
        raise ValueError("Empty mission response")
    return dict(sorted(rows.items()))


def parse_page(content, number, mission):
    html = content.decode("utf-8")
    heading = re.search(r"<h3>\s*Apollo Sample\s*(\d*)\s*</h3>", html)
    if not heading or heading[1] not in ("", number) or "</html>" not in html.lower():
        raise ValueError(f"Unexpected NASA page for {number}")
    # Residues can have photographs even when the page has no specimen header.
    photos = list(
        dict.fromkeys(
            re.findall(r'photoinfo\.cfm\?photo=([^"]+)"', html, re.IGNORECASE)
        )
    )
    if any(not re.fullmatch(r"[\w,-]+", p, re.ASCII) for p in photos):
        raise ValueError(f"Unsupported photo identifier for {number}")
    docs = re.findall(
        rf'/lunar/((?:lsc|catalogs/apollo{mission})/[^"]+)\.pdf"', html, re.IGNORECASE
    )
    return bool(heading[1]), photos, sorted(set(docs))


def document_key(path, mission):
    if path == f"lsc/A{mission}drill" or re.fullmatch(
        r"lsc/(?:\d{5}[A-Za-z]?|Drive_tubes)", path, re.ASCII
    ):
        return ("compendium", path.removeprefix("lsc/"))
    prefix = f"catalogs/apollo{mission}/"
    if re.fullmatch(prefix + r"(?:part[1-3]/)?\d{5}", path, re.ASCII):
        return ("catalog", path.removeprefix(prefix))
    raise ValueError(f"Review NASA document path {path!r}")


def tsv(rows):
    stream = io.StringIO()
    csv.writer(stream, delimiter="\t", lineterminator="\n").writerows(rows)
    return stream.getvalue()


def search_membership(html, records, mission):
    """Cross-check the independently filtered mission search before export."""
    listed = set(re.findall(r'sampleinfo\.cfm\?sample=(\d{5})"', html))
    if not listed or f"Mission: Apollo {mission}<" not in html:
        raise ValueError(f"Unexpected NASA Apollo {mission} search response")
    missing = listed - records.keys()
    if missing:
        raise ValueError(f"NASA search entries missing in API: {sorted(missing)}")
    return listed


def render(records, pages, mission, overrides, indexes, listed):
    """Return the processing evidence and application indexes as UTF-8 strings."""
    if records.keys() != pages.keys():
        raise ValueError("Incomplete NASA sample lookup")
    old = indexes / "geoSampleMetadata.json"
    if old.is_file():
        removed = json.loads(old.read_bytes()).keys() - records.keys()
        if removed:
            raise ValueError(f"Missing previous API specimens: {sorted(removed)}")

    files, metadata = {}, {}
    inventory = ["sample|site|material|grams|firstPhoto"]
    specimens = [list(FIELDS)]
    evidence = [
        [
            "sample",
            "page_sha256",
            "in_search",
            "has_heading",
            "photo_count",
            "source_documents",
        ]
    ]
    documents = {}
    for number, row in records.items():
        content = pages[number]
        has_page, photos, docs = parse_page(content, number, mission)
        if not has_page and row["SAMPLETYPE"] != "Residue":
            raise ValueError(f"Missing NASA specimen heading for {number}")
        documents[number] = {path.strip() for path in docs}
        evidence.append(
            [
                number,
                hashlib.sha256(content).hexdigest(),
                int(number in listed),
                int(has_page),
                len(photos),
                json.dumps(docs),
            ]
        )
        photo_file = f"geosampledetails/{number}.csv"
        old = indexes / photo_file
        if old.exists():
            prior = old.read_text(encoding="utf-8").strip().split("|")
            # Keep older photographs if NASA no longer lists them.
            current = {p.lower() for p in photos}
            photos.extend(p for p in prior if p and p.lower() not in current)
        if photos:
            files[photo_file] = "|".join(photos) + "\n"
        metadata[number] = {**row, "HASPAGE": has_page, "HASPHOTOS": bool(photos)}
        station = row["STATION"] or row["LANDMARK"] or ""
        material = " · ".join(
            s.strip() for s in [row["SAMPLETYPE"], row["SAMPLESUBTYPE"]] if s
        )
        grams = f"{row['ORIGINALWEIGHT']:.3f}"
        fields = [number, station, material, grams, photos[0] if photos else ""]
        if any(re.search(r"[|\r\n]", field) for field in fields):
            raise ValueError(f"Invalid inventory fields for {number}")
        inventory.append("|".join(fields))
        specimens.append(
            [grams if k == "grams" else row[key] for k, key in FIELDS.items()]
        )

    for fix in overrides:
        for number in fix["samples"].split(","):
            docs = documents[number]
            if source := fix["source"]:
                if source not in docs:
                    raise ValueError(f"NASA link changed, review {source}")
                docs.remove(source)
            docs.add(fix["document"])
    by_document = defaultdict(list)
    for number, paths in documents.items():
        for path in paths:
            by_document[document_key(path, mission)].append(number)
    if not by_document:
        raise ValueError("No sample documents found")
    files["geoCompendiumData.csv"] = "".join(
        f"{name}|{'`'.join(ids)}|{kind}\n"
        for (kind, name), ids in sorted(by_document.items())
    )
    files["geoSampleInventory.csv"] = "\n".join(inventory) + "\n"
    files["geoSampleMetadata.json"] = (
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n"
    )
    return {"specimens.tsv": tsv(specimens), "curation_pages.tsv": tsv(evidence)}, files


def check_links(files, mission, run, offline):
    """Check actual AiRT2 targets. Cache only successful responses for resumption."""
    paths = {}
    for line in files["geoCompendiumData.csv"].splitlines():
        name, _, kind = line.split("|")
        prefix = "lsc" if kind == "compendium" else f"catalogs/apollo{mission}"
        paths[f"{prefix}/{name}.pdf"] = "application/pdf"
    for line in files["geoSampleInventory.csv"].splitlines()[1:]:
        if photo := line.split("|")[-1]:
            paths[f"samplecatalog/photos/thumbs/{photo}.jpg"] = "image/jpeg"
    cache = run / "links.json"
    checked = json.loads(cache.read_bytes()) if cache.exists() else {}
    rows = [["url", "status", "content_type"]]
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for path, expected in sorted(paths.items()):
            if path not in checked:
                if offline:
                    raise ValueError(f"Unverified resource {path}")
                time.sleep(0.32)
                response = client.head(NASA + path)
                response.raise_for_status()
                mime = response.headers.get("Content-Type", "").split(";")[0]
                if mime != expected:
                    raise ValueError(f"Unexpected response for {path}: {mime}")
                checked[path] = [response.status_code, mime]
                save(cache, json.dumps(checked, indent=2) + "\n")
            if checked[path] != [200, expected]:
                raise ValueError(f"Invalid cached response for {path}")
            rows.append([NASA + path, *checked[path]])
    return tsv(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mission", choices=["11", "12", "14", "15", "16", "17"])
    parser.add_argument("--run", type=Path, help="Resume a particular download")
    parser.add_argument("--indexes", type=Path, help="Local AiRT2 mission indexes")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument(
        "--check-links",
        action="store_true",
        help="Validate all PDFs and first thumbnails",
    )
    parser.add_argument(
        "--publish", action="store_true", help="Apply to local checkout"
    )
    args = parser.parse_args()
    if args.offline and not args.run:
        parser.error("--offline requires --run")
    mission = args.mission
    run = args.run or ROOT / ".local/samples" / mission / "catalog" / datetime.now(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%SZ")
    indexes = args.indexes or ROOT.parent / "AiRT2/public" / mission / "indexes"
    catalog = ROOT / "MISSION_DATA" / mission / "catalog/samples"
    if (run / "indexes").resolve() == indexes.resolve() or (
        run / "catalog"
    ).resolve() == catalog.resolve():
        parser.error("Stage in a separate run directory")
    print(f"Run directory: {run}", flush=True)
    with httpx.Client(timeout=40, follow_redirects=True) as client:
        nasa = Curator(client, run, args.offline)
        response = nasa.fetch(
            "mission.json", f"samplesbymission/Apollo%20{mission}", base=API
        )
        records = parse_mission(response, mission)
        search = nasa.fetch(
            "catalog.html",
            "samplecatalog/sample_results_list.cfm",
            {
                "tabType": "mission",
                "missionOptions": f"Apollo {mission}",
                "searchmission": "Search",
            },
        )
        listed = search_membership(search.decode("utf-8"), records, mission)

        def page(number):
            return nasa.fetch(
                f"details/{number}.html",
                f"samplecatalog/sampleinfo.cfm?sample={number}",
            )

        with ThreadPoolExecutor(max_workers=3) as pool:
            pages = dict(zip(records, pool.map(page, records), strict=True))

    overrides = catalog / "document_overrides.tsv"
    fixes = []
    if overrides.exists():
        with overrides.open(encoding="utf-8", newline="") as f:
            fixes = list(csv.DictReader(f, delimiter="\t"))
    evidence, files = render(records, pages, mission, fixes, indexes, listed)
    if args.check_links:
        evidence["link_checks.tsv"] = check_links(files, mission, run, args.offline)
    evidence["mission.json"] = (
        response.decode("utf-8").replace("\r\n", "\n").rstrip() + "\n"
    )
    changes = {}
    for directory, target, output in [
        ("catalog", catalog, evidence),
        ("indexes", indexes, files),
    ]:
        for name, value in output.items():
            save(run / directory / name, value)
            destination = target / name
            if not destination.exists() or destination.read_bytes() != value.encode():
                changes[f"{directory}/{name}"] = destination
    save(run / "changes.json", json.dumps(list(changes), indent=2) + "\n")
    print(
        f"{len(records)} API records, {len(listed)} in search, {len(files) - 3} photo lists, "
        f"{len(files['geoCompendiumData.csv'].splitlines())} PDFs, {len(changes)} changes"
    )
    if args.publish:
        for path, destination in changes.items():
            save(destination, (run / path).read_bytes())


if __name__ == "__main__":
    main()
