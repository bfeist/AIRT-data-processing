"""Build independent Apollo 15 video clips from reviewed source ranges and timing evidence."""

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
from video_sources import CATALOG, ROOT, read_table, sources, write_table

sys.path.insert(0, str(ROOT / "scripts"))
from airt import video
from airt.video import active as active, fit as fit, number, timing_breaks
from airt15._mission import APOLLO, GET_ZERO_UTC

VIDEO_ROOT = APOLLO.video.parent


def build(rows, edits, anchors, web=False):
    return video.build(rows, edits, anchors, mission=APOLLO, get_zero_utc=GET_ZERO_UTC, web=web)


def broadcast_edits(catalog):
    if not (catalog / "bbc_cuts.tsv").exists():
        return
    pilots = read_table(catalog / "bbc_alignment.tsv")
    extra = catalog / "bbc_markers.tsv"
    by_id = {}
    if extra.exists():
        for point in read_table(extra):
            by_id.setdefault(point["id"], []).append(point)
    excluded = read_table(catalog / "bbc_repeats.tsv")
    inventory = sources(catalog)
    for row in read_table(catalog / "bbc_cuts.tsv"):
        sid = row["source"]
        a, b = number(row["in_s"]), number(row["out_s"])
        master = inventory[sid]
        if row.get("simulation", "0") != str(
            int(row["title"].startswith("SIMULATION · "))
        ):
            raise ValueError(f"Check simulation label {sid}")
        if (
            master["family"] != "bbc"
            or not 0 <= a < b <= number(master["video_duration_s"])
            or any(abs(t * 25 - round(t * 25)) > 1e-6 for t in (a, b))
        ):
            raise ValueError(f"Invalid PAL cut {sid}")
        if any(
            e["source"] == sid
            and a <= number(e["last_sample_s"])
            and b > number(e["first_sample_s"])
            for e in excluded
        ):
            raise ValueError(f"Overlaps DVD exclusion {sid}")
        matches = [
            (number(p["file_s"]), number(p["get_s"]))
            for p in by_id.get(row["id"], pilots)
            if p["source"] == sid
            and p["reference"] == row["reference"]
            and number(p["correlation"]) >= 0.35
        ]
        if len(matches) < 3 or len(matches) != int(row["markers"]):
            raise ValueError(f"Missing broadcast markers {sid}")
        x, y = np.array(sorted(matches)).T
        m, c = np.polyfit(x, y, 1)
        if (
            x[0] > a
            or x[-1] < b
            or min(np.diff(x)) <= 0
            or max(np.diff(x)) > 5
            or not 0.99 <= m <= 1.01
            or max(abs(m * x + c - y)) > 0.01
            or abs(m * a + c - number(row["get_start_s"])) > 1e-6
            or abs(m * b + c - number(row["get_end_s"])) > 1e-6
        ):
            raise ValueError(f"Check broadcast clock {sid}")
        yield row


def web_edits(catalog):
    """Freeze each rendition to the reviewed source interval and GET endpoints."""
    pilot = {c["id"]: c for c in compile_index(catalog)["clips"]}
    cuts = {}
    for edit in read_table(catalog / "clips.tsv"):
        c = pilot[edit["id"]]
        cuts[c["id"]] = (edit, c["start"], c["end"], c["title"])
    for r in read_table(catalog / "dvd_review.tsv"):
        key = dvd_id(r)
        if key in cuts or r["status"] != "review":
            raise ValueError(f"Check DVD selection {key}")
        cuts[key] = (r, r["get_start_s"], r["get_end_s"], r["subject"])
    for r in broadcast_edits(catalog):
        key = r["id"]
        if key in cuts:
            raise ValueError(f"Duplicate broadcast selection {key}")
        cuts[key] = (r, r["get_start_s"], r["get_end_s"], r["title"])
    for key, (r, start, end, title) in cuts.items():
        yield {
            "id": key,
            "source": r["source"],
            "in_s": r["in_s"],
            "out_s": r["out_s"],
            "get_start_s": str(start),
            "get_end_s": str(end),
            "title": title,
            "simulation": r.get("simulation", "0"),
        }


def dvd_id(row):
    return row["source"].lower() + "-" + str(round(number(row["in_s"]) * 1000))


def compile_renditions(catalog):
    selections = {r["id"]: r for r in web_edits(catalog)}
    edits = read_table(catalog / "web.tsv")
    bounds = {}
    for edit in edits:
        key = edit["id"]
        if any(edit[k] != v for k, v in selections[key].items()):
            raise ValueError(f"Review changed edit {key}")
        if not re.fullmatch(r"[0-9a-f]{64}", edit["sha256"]):
            raise ValueError(f"Missing rendition digest for {key}")
        # GET already resolved from the original fits.
        edit.update(stream="", fit_in_s="", fit_out_s="")
        row = bounds.setdefault(
            edit["source"], {"video_start_s": 0, "video_duration_s": 0}
        )
        row["video_duration_s"] = max(row["video_duration_s"], number(edit["out_s"]))
    return build(bounds, edits, [], web=True)


def compile_index(catalog=CATALOG, web=False):
    if web and (catalog / "web.tsv").exists():
        return compile_renditions(catalog)
    return build(
        sources(catalog),
        read_table(catalog / "clips.tsv"),
        read_table(catalog / "anchors.tsv"),
        web,
    )


def without_simulations(index):
    return {**index, "clips": [c for c in index["clips"] if not c.get("simulation")]}


def render(index):
    return (
        json.dumps(index, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    ).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument(
        "--web", action="store_true", help="Export approved clips with media paths only"
    )
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--relative", action="store_true", help="Resolve web clips beside the index"
    )
    parser.add_argument(
        "--exclude-simulations",
        action="store_true",
        help="Omit flagged simulations from the web index",
    )
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--breaks", type=Path, help="Write suspected jumps from anchors.tsv and exit"
    )
    parser.add_argument(
        "--at", type=number, help="Inspect all active clips at signed GET seconds"
    )
    args = parser.parse_args()
    if args.breaks:
        jumps = list(timing_breaks(read_table(args.catalog / "anchors.tsv")))
        write_table(
            args.breaks,
            jumps,
            fields=[
                "source",
                "stream",
                "left_s",
                "right_s",
                "offset_change_s",
                "reason",
            ],
        )
        print(len(jumps), "possible timing breaks")
        return
    if args.web and not args.out:
        parser.error("Web export needs an explicit --out")
    index = compile_index(args.catalog, args.web)
    if args.exclude_simulations:
        if not args.web:
            parser.error("--exclude-simulations requires --web")
        index = without_simulations(index)
    if args.relative:
        if not args.web:
            parser.error("--relative requires --web")
        index["baseUrl"] = "./"
        if args.out.parent.name == "A15":
            for clip in index["clips"]:
                clip["file"] = clip["file"].removeprefix("A15/")
    directory = ROOT / ".local/video" if args.catalog == CATALOG else args.catalog
    target = args.out or directory / "preview.json"
    data = render(index)
    if args.check:
        if target.read_bytes() != data:
            raise ValueError(f"Stale index {target}")
    elif args.at is None or args.out:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(len(index["clips"]), "clips")
    if args.at is not None:
        print(json.dumps(active(index, args.at), indent=2))


if __name__ == "__main__":
    main()
