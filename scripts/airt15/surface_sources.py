"""Acquire the Apollo 15 LROC traverse and PDS3 stereo products."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from urllib.request import urlopen

from bs4 import BeautifulSoup


CATALOG = Path(__file__).resolve().parents[2] / "MISSION_DATA/15/catalog/surface"
RAW = CATALOG / "raw"
LOCK = CATALOG / "sources.json"
HOST = "https://lroc.im-ldi.com"
PAGE = HOST + "/featured_sites/apollo-15/temporal-traverse"
PDS = "https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM"
PRODUCTS = {
    "APOLLO15_2": ["E260N0036", "M1121209902_120CM", "M1121209902_5M"],
    "APOLLO15": ["E261N0036", "M111571816_50CM", "M111571816_2M"],
}


def discover():
    with urlopen(PAGE, timeout=45) as response:
        page = BeautifulSoup(response.read(), "html.parser")
    site = json.loads(page.select_one("#featuredSiteInit")["data-imagedata"])
    files = {}
    for eva in site["traverse"]:
        for key in ("imageFileName", "transcriptFileName"):
            path = eva[key]
            files[Path(path).name] = HOST + path
    for person in site["traverser"]:
        for route in person["traverseRoute"]:
            for key in ("geoJsonPointFileName", "geoJsonRouteFileName"):
                path = route[key]
                files[Path(path).name] = HOST + path
    if len(files) != 24 or not all(
        url.startswith(HOST + "/geojson/apollo_15_eva") for url in files.values()
    ):
        raise ValueError("Unexpected Apollo 15 traverse inventory")
    for site_id, products in PRODUCTS.items():
        for product in products:
            name = f"NAC_DTM_{site_id}_{product}.IMG"
            files[name] = f"{PDS}/{site_id}/{name}"
    return {
        "page": PAGE,
        "originLonLat": [site["longitude"], site["latitude"]],
        "launchToEvaSeconds": {e["name"]: e["launchToEvaSeconds"] for e in site["traverse"]},
        "files": {name: {"url": url} for name, url in sorted(files.items())},
    }


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def acquire(inventory, offline=False, raw=RAW):
    raw.mkdir(parents=True, exist_ok=True)
    for name, source in inventory["files"].items():
        path = raw / name
        pending = path.with_suffix(path.suffix + ".partial")
        candidate = path
        if not path.exists() and not offline:
            print("Fetching", name, flush=True)
            with urlopen(source["url"], timeout=120) as response, pending.open("wb") as out:
                if name.endswith(".IMG"):
                    shutil.copyfileobj(response, out, 1024 * 1024)
                else:
                    # Keep even malformed upstream JSON as evidence. Only normalize EOL.
                    data = response.read()
                    if name.endswith(".LBL"):
                        data = data.replace(b"\r\r\n", b"\n")
                    out.write(data.replace(b"\r\n", b"\n"))
                if response.headers.get("Content-Length") and name.endswith(".IMG"):
                    if out.tell() != int(response.headers["Content-Length"]):
                        raise ValueError(f"Short download of {name}")
            candidate = pending
        digest = sha256(candidate)
        if digest != source.get("sha256", digest):
            raise ValueError(f"Unexpected SHA-256 for {candidate}")
        if candidate == pending:
            pending.replace(path)
        source.update(bytes=path.stat().st_size, sha256=digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Only verify cached files")
    args = parser.parse_args()
    if LOCK.exists():
        inventory = json.loads(LOCK.read_bytes())
        if not args.offline:
            live = discover()
            pinned = {**inventory, "files": {
                name: {"url": item["url"]} for name, item in inventory["files"].items()
            }}
            if live != pinned:
                raise ValueError("LROC configuration changed. Review before updating the catalog.")
    elif args.offline:
        parser.error("Missing source inventory")
    else:
        inventory = discover()
    acquire(inventory, args.offline)
    if not LOCK.exists():
        LOCK.write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf8", newline="\n")
    print(f"Verified {len(inventory['files'])} LROC files")
