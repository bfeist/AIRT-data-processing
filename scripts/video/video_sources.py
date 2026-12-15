"""Inventory Apollo 15 picture sources without copying or transcoding them."""

import argparse
import csv
import json
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "MISSION_DATA/15/catalog/video"
BBC = Path("O:/BBC Apollo Coverage/Apollo 15")
MASTERS = Path("O:/Master 5/Apollo 15")
sys.path.insert(0, str(ROOT / "scripts/00_common"))
from dvds.dvd_sources import DVD_ROOT, dvd_label


def read_table(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def write_table(path, rows, fields=None):
    if not rows and not fields:
        raise ValueError(f"No rows for {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=fields or rows[0], delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def movie_header_first(path):
    """Walk top-level ISO BMFF boxes. Never read the media payload."""
    with path.open("rb") as f:
        while len(header := f.read(8)) == 8:
            size, tag = struct.unpack(">I4s", header)
            if tag in (b"moov", b"mdat"):
                return "yes" if tag == b"moov" else "no"
            if size == 1:
                size = struct.unpack(">Q", f.read(8))[0]
                size -= 8
            if size < 8:
                break
            f.seek(size - 8, 1)
    return "unknown"


def probe(item):
    family, path = item
    if family == "bbc":
        sid = "BBC-" + path.stem.removeprefix("APOLLO_15_").replace("_", "-")
    elif family == "dvd":
        sid = dvd_label(path.name)
    else:
        sid = "M5-" + path.stem.split("_20")[0]
    streams = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                (
                    "stream=codec_type,codec_name,codec_tag_string,profile,pix_fmt,width,height,display_aspect_ratio,"
                    "field_order,avg_frame_rate,start_time,duration,channels,bit_rate:format=start_time"
                ),
                "-of",
                "json",
                str(path),
            ]
        )
    )
    (v,) = [s for s in streams["streams"] if s["codec_type"] == "video"]
    audio = [s for s in streams["streams"] if s["codec_type"] == "audio"]
    origin = float(streams["format"]["start_time"])
    return {
        "source": sid,
        "family": family,
        "filename": path.name,
        "bytes": path.stat().st_size,
        "origin_s": origin,
        "video_start_s": round(float(v["start_time"]) - origin, 6),
        "video_duration_s": v["duration"],
        "codec": v["codec_name"],
        "profile": v.get("profile", ""),
        "pixel_format": v["pix_fmt"],
        "width": v["width"],
        "height": v["height"],
        "aspect": v.get("display_aspect_ratio", ""),
        "fps": v["avg_frame_rate"],
        "fields": v.get("field_order", ""),
        "video_bps": v.get("bit_rate", ""),
        "header_first": movie_header_first(path)
        if path.suffix.lower() != ".mxf"
        else "",
        "audio": "|".join(
            f"{a.get('codec_name') or a['codec_tag_string']}/{a['channels']}"
            for a in audio
        ),
        "audio_start_s": "|".join(
            str(round(float(a["start_time"]) - origin, 6)) for a in audio
        ),
    }


def sources(catalog=CATALOG):
    rows = read_table(catalog / "sources.tsv")
    data = {r["source"]: r for r in rows}
    if len(rows) != len(data):
        raise ValueError("Duplicate source ID")
    return data


def media_path(row, dvd=DVD_ROOT, masters=MASTERS, bbc=BBC):
    path = {"dvd": dvd, "master5": masters, "bbc": bbc}[row["family"]] / row["filename"]
    if path.stat().st_size != int(row["bytes"]):
        raise ValueError(f"Source size changed for {path}")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dvd", type=Path, default=DVD_ROOT)
    parser.add_argument("--masters", type=Path, default=MASTERS)
    parser.add_argument("--bbc", type=Path, default=BBC)
    parser.add_argument(
        "--bbc-only",
        action="store_true",
        help="Refresh BBC entries using the catalog for other families",
    )
    parser.add_argument("--out", type=Path, default=CATALOG / "sources.tsv")
    args = parser.parse_args()
    rows = []
    folders = [("bbc", args.bbc)]
    if args.bbc_only:
        rows = [r for r in sources().values() if r["family"] != "bbc"]
    else:
        folders = [("dvd", args.dvd), ("master5", args.masters)] + folders
    for family, folder in folders:
        files = sorted(
            p for p in folder.iterdir() if p.suffix.lower() in {".mp4", ".mov", ".mxf"}
        )
        if not files:
            raise ValueError(f"No videos in {folder}")
        with ThreadPoolExecutor(max_workers=3) as pool:
            found = list(pool.map(probe, [(family, p) for p in files]))
        print(
            family,
            len(found),
            sum(float(r["video_duration_s"]) for r in found) / 3600,
            "hours",
        )
        rows.extend(found)
    if len({r["source"] for r in rows}) != len(rows):
        raise ValueError("Duplicate source ID")
    write_table(args.out, rows)


if __name__ == "__main__":
    main()
