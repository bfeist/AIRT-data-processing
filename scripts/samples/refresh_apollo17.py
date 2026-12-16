# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4>=4.12,<5", "httpx>=0.28,<1", "openpyxl>=3.1,<4"]
# ///
"""Refresh Apollo 17 NASA curation and ADS data into a reviewable staging directory."""

import argparse
import json
import os
import re
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from threading import Lock

import httpx
from bs4 import BeautifulSoup
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT.parent / "AiRT2/public/17/indexes"
NASA = "https://curator.jsc.nasa.gov/lunar/"
ADS = "https://api.adsabs.harvard.edu/v1/search/query"


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    tmp.replace(path)


def parse_catalog(html):
    catalog = {}
    for row in BeautifulSoup(html, "html.parser").select("table#mission tbody tr"):
        cells = [
            " ".join(td.get_text(" ", strip=True).split()) for td in row.find_all("td")
        ]
        number, mission, site, material, grams = cells[:5]
        if (
            mission != "Apollo 17"
            or not re.fullmatch(r"7\d{4}", number)
            or number in catalog
        ):
            raise ValueError(f"Unexpected mission catalog entry: {number}")
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", grams) or not material:
            raise ValueError(f"Incomplete specimen metadata: {number}")
        station = (
            site.removeprefix("Station ").split(" \u00bb ")[0].removeprefix("\u00bb ")
        )
        catalog[number] = [station, material.replace(" \u00bb ", " \u00b7 "), grams]
    if not catalog:
        raise ValueError("Empty Apollo 17 catalog")
    return catalog


class Curator:
    def __init__(self, client, cache, offline=False):
        self.offline = offline
        self.client = client
        self.cache = cache
        self.lock = Lock()
        self.next_request = 0

    def fetch(self, name, url, data=None, *, base=NASA):
        path = self.cache / name
        if path.exists():
            return path.read_bytes()
        if self.offline:
            raise FileNotFoundError(path)
        for attempt in range(4):
            with self.lock:
                time.sleep(max(0, self.next_request - time.monotonic()))
                self.next_request = time.monotonic() + 0.32
            try:
                response = self.client.request(
                    "POST" if data else "GET", base + url, data=data
                )
                response.raise_for_status()
                save(path, response.content)
                return response.content
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                if attempt == 3:
                    raise
                delay = 2 ** (attempt + 1)
                if isinstance(exc, httpx.HTTPStatusError):
                    if exc.response.status_code not in (429, 500, 502, 503, 504):
                        raise
                    delay = max(
                        delay, int(exc.response.headers.get("Retry-After", "5"))
                    )
                with self.lock:
                    self.next_request = max(self.next_request, time.monotonic() + delay)

    def inventory(self):
        html = self.fetch(
            "catalog.html",
            "samplecatalog/sample_results_list.cfm",
            {
                "tabType": "mission",
                "missionOptions": "Apollo 17",
                "searchmission": "Search",
            },
        )
        return parse_catalog(html.decode("utf-8"))

    def sample(self, number):
        page = self.fetch(
            f"details/{number}.html", f"samplecatalog/sampleinfo.cfm?sample={number}"
        )
        if f"Apollo Sample {number}".encode() not in page:
            raise ValueError(f"Invalid NASA sample page {number}")
        photos = re.findall(rb'photoinfo\.cfm\?photo=([\w,-]+)"', page, re.IGNORECASE)
        if re.search(rb">\s*References\s*</td>", page, re.IGNORECASE):
            self.fetch(
                f"papers/{number}.xlsx",
                f"references/search_results.cfm?type=xcel&samplename={number}",
            )
        return list(dict.fromkeys(p.decode().lower() for p in photos))


def download(curator, numbers):
    result = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i, photos in enumerate(pool.map(curator.sample, numbers), 1):
            result[numbers[i - 1]] = photos
            if i % 50 == 0 or i == len(numbers):
                print(f"NASA sample pages {i}/{len(numbers)}", flush=True)

    return result


def clean(value):
    if value is None or value == "nan":
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return " ".join(str(value).replace("|", " ").split())


def nasa_papers(path, expected_sample=None):
    data = path.read_bytes()
    if b"No references found" in data:
        return
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", message="Workbook contains no default style.*"
        )
        book = load_workbook(BytesIO(data), read_only=True, data_only=True)
    try:
        rows = book.active.values
        header = next(rows)
        columns = [
            "PublicationYear",
            "Title",
            "Authors",
            "Journal",
            "Volume",
            "Pages",
            "DOI",
        ]
        if not set(columns).issubset(header):
            raise ValueError(f"Unexpected NASA reference columns for {path.stem}")
        for row in rows:
            year, title, authors, journal, volume, pages, doi = (
                clean(row[header.index(column)]) for column in columns
            )
            if not title and not year:
                continue
            if expected_sample is not None and expected_sample not in re.findall(
                r"\b\d{5}\b", clean(row[header.index("Samples")])
            ):
                raise ValueError(
                    f"NASA reference does not list {expected_sample}: {title}"
                )
            if doi.startswith("10."):
                doi = "https://doi.org/" + doi
            yield ["", year, title, authors, journal, volume, "", pages, "", doi]
    finally:
        book.close()


def ads_token():
    if os.environ.get("ADS_API_TOKEN"):
        return os.environ["ADS_API_TOKEN"]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "ADS_API_TOKEN":
                return value.strip().strip("'").strip('"')
    return ""


def fetch_ads(client, token, directory, numbers, *, lunar_only=False):
    for i, number in enumerate(numbers, 1):
        path = directory / f"{number}.json"
        if path.exists():
            continue
        time.sleep(0.5)
        response = client.get(
            ADS,
            headers={"Authorization": "Bearer " + token},
            params={
                "q": f"Apollo abstract:{number}"
                + (" (lunar OR Moon)" if lunar_only else ""),
                "rows": 1000,
                "fl": "bibcode,title,author,year,pub,volume,issue,page,doi",
            },
        )
        response.raise_for_status()
        payload = response.json()["response"]
        if len(payload["docs"]) != payload["numFound"]:
            raise ValueError(f"Incomplete ADS result for {number}")
        save(path, json.dumps(payload["docs"], ensure_ascii=False))
        if i % 50 == 0:
            print(f"ADS searches {i}/{len(numbers)}", flush=True)


def ads_papers(path):
    for item in json.loads(path.read_text(encoding="utf-8")):
        doi = (item.get("doi") or [""])[0]
        yield [
            clean(value)
            for value in (
                item["bibcode"],
                item.get("year"),
                item["title"][0],
                ", ".join(item.get("author") or []),
                item.get("pub"),
                item.get("volume"),
                item.get("issue"),
                ", ".join(item.get("page") or []),
                "",
                "https://doi.org/" + doi if doi else "",
            )
        ]


def paper_index(original, cache, numbers):
    # Preserve every published row. For new matches union the sample sets,
    # including cases where the legacy merge selected just one source.
    header, *lines = original.splitlines()
    if not header.startswith("Bibcode|Year|Title|") or not lines:
        raise ValueError("Missing baseline bibliography")
    papers = []
    by_bibcode = {}
    by_title = {}

    def add(fields, ids, baseline=False):
        bibcode, year, title = fields[:3]
        if not title or not re.fullmatch(r"\d{4}", year) or len(fields) != 10:
            raise ValueError(f"Invalid publication for {ids}: {fields[:3]}")
        key = year, " ".join(title.casefold().split())
        match = by_bibcode.get(bibcode) or by_title.get(key)
        if baseline or match is None:
            match = (fields, set())
            papers.append(match)
        elif not match[0][9] and fields[9]:
            match[0][9] = fields[9]
        match[1].update(ids)
        if bibcode:
            by_bibcode[bibcode] = match
        by_title.setdefault(key, match)

    for line in lines:
        fields = line.split("|")
        add(fields[:10], re.findall(r"\b7\d{4}\b", fields[10]), baseline=True)
    for number in numbers:
        # The archived per-sample ADS files preserve associations that were
        # lost when the old export preferred the curation version of a title.
        archived = (
            ROOT
            / "MISSION_DATA/17/Processing_Scripts/papers/ads_papers"
            / f"{number}.csv"
        )
        if archived.exists():
            for line in archived.read_text(encoding="utf-8-sig").splitlines():
                fields = line.split("|")
                fields[8] = ""  # Do not publish abstracts.
                add(fields, [number])
        nasa = cache / "papers" / f"{number}.xlsx"
        if nasa.exists():
            for fields in nasa_papers(nasa):
                add(fields, [number])
        ads = cache / "ads" / f"{number}.json"
        if ads.exists():
            for fields in ads_papers(ads):
                add(fields, [number])
    output = [header]
    for fields, ids in sorted(papers, key=lambda paper: paper[0][1], reverse=True):
        output.append("|".join([*fields, "; ".join(sorted(ids)), ""]))
    return "\n".join(output) + "\n"


def bag_numbers(index):
    numbers = set()
    for line in (index / "geoData.csv").read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            numbers.update(re.findall(r"\b7\d{4}\b", line.split("|")[5]))
    if not numbers:
        raise ValueError("Missing mission bag numbers")
    return numbers


def generate(index, cache, catalog, photos):
    # Only the inventory, bibliography and photo lists are generated.
    # Container assignments and compendium links are curated separately.
    bag_ids = bag_numbers(index)
    if catalog.keys() != photos.keys():
        raise ValueError("Incomplete NASA photo lookup")
    inventory_name = "geoSampleInventory.csv"
    old = index / inventory_name
    if old.exists():
        previous = {
            line.split("|")[0]
            for line in old.read_text(encoding="utf-8").splitlines()[1:]
        }
        missing = previous - catalog.keys() - bag_ids
        if missing:
            raise ValueError(
                f"NASA catalog would drop sample numbers: {sorted(missing)}"
            )
        lost_metadata = [
            line[:5]
            for line in old.read_text(encoding="utf-8").splitlines()[1:]
            if line.split("|")[2] and line[:5] not in catalog
        ]
        if lost_metadata:
            raise ValueError(f"Missing NASA metadata for {lost_metadata}")

    rows = ["sample|site|material|grams|firstPhoto"]
    files = {}
    numbers = sorted(bag_ids | catalog.keys())
    for number in numbers:
        name = f"geosampledetails/{number}.csv"
        prior = (
            (index / name).read_text(encoding="utf-8").strip().split("|")
            if (index / name).exists()
            else []
        )
        images = list(dict.fromkeys([*prior, *photos.get(number, [])]))
        if images:
            files[name] = "|".join(images)
        fields = catalog.get(number, ["", "", ""])
        if any("|" in field or "\n" in field for field in fields):
            raise ValueError(f"Invalid inventory fields for {number}")
        rows.append("|".join([number, *fields, images[0] if images else ""]))
    files[inventory_name] = "\n".join(rows) + "\n"
    original = (index / "paperData.csv").read_text(encoding="utf-8")
    files["paperData.csv"] = paper_index(original, cache, numbers)
    print(
        f"{len(catalog)} NASA samples, {len(numbers)} total numbers, {len(files) - 2} photo lists"
    )
    print(
        f"Publications: {len(original.splitlines()) - 1} -> {len(files['paperData.csv'].splitlines()) - 1}"
    )
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--indexes", type=Path, default=INDEX, help="AiRT2 public/17/indexes directory"
    )
    parser.add_argument(
        "--run", type=Path, help="Resume a specific local run directory"
    )
    parser.add_argument(
        "--offline", action="store_true", help="Require a complete cached NASA run"
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Apply changed files to the local index directory",
    )
    args = parser.parse_args()
    if args.offline and not args.run:
        parser.error("--offline requires --run")
    run = args.run or ROOT / ".local/samples/17" / datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%SZ"
    )
    if (run / "indexes").resolve() == args.indexes.resolve():
        parser.error("Choose a staging directory outside the published indexes")
    print(f"Run directory: {run}", flush=True)
    token = ads_token()
    with httpx.Client(timeout=30) as client:
        curator = Curator(client, run, args.offline)
        catalog = curator.inventory()
        photos = download(curator, sorted(catalog))
        if token and not args.offline:
            numbers = sorted(catalog.keys() | bag_numbers(args.indexes))
            fetch_ads(client, token, run / "ads", numbers)
        else:
            print(
                "No live ADS requests. Keeping archived, cached and previously published references."
            )
    files = generate(args.indexes, run, catalog, photos)
    changed = []
    for name, content in files.items():
        save(run / "indexes" / name, content)
        target = args.indexes / name
        if not target.exists() or target.read_text(encoding="utf-8") != content:
            changed.append(name)
    save(run / "changes.json", json.dumps(changed, indent=2) + "\n")
    print(f"Staged {len(changed)} changes in {run / 'indexes'}")
    if args.publish:
        for name in changed:
            save(args.indexes / name, files[name])
        print(f"Updated {len(changed)} local index files")


if __name__ == "__main__":
    main()
