"""Build independent Apollo 15 video clips from reviewed source ranges and timing evidence."""

import argparse
import json
import math
import re
from itertools import pairwise
from pathlib import Path

import numpy as np
from video_sources import CATALOG, ROOT, read_table, sources, write_table

MAX_GAP = 20
VIDEO_ROOT = Path("N:/Projects/Apollo/video.apolloinrealtime.org")


def jump_limit(gap):
    # Allow for the 25 ms search grid, local variation and 1% clock drift.
    return 0.125 + gap * 0.01


def number(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"Invalid time {value}")
    return result


def timing_breaks(anchors):
    """Report gaps and sudden offset changes between successive marker centres."""
    groups = {}
    for p in anchors:
        groups.setdefault((p["source"], p["stream"]), []).append(p)
    for (source, stream), points in sorted(groups.items()):
        for a, b in pairwise(sorted(points, key=lambda p: number(p["file_s"]))):
            left, right = number(a["file_s"]), number(b["file_s"])
            gap = right - left
            jump = number(b["get_s"]) - number(a["get_s"]) - gap
            if gap <= 0:
                raise ValueError(f"Duplicate marker on {source} a:{stream} at {left}")
            if gap > MAX_GAP or abs(jump) > jump_limit(gap):
                yield {
                    "source": source,
                    "stream": stream,
                    "left_s": left,
                    "right_s": right,
                    "offset_change_s": round(jump, 5),
                    "reason": "gap" if gap > MAX_GAP else "jump",
                }


def fit(points, lo, hi, fit_range=None):
    """Fit GET as a function of file seconds within one continuous take only."""
    a, b = fit_range or (lo, hi)
    if not a <= lo < hi <= b:
        raise ValueError("Fit interval must contain picture")
    pairs = sorted(
        (number(p["file_s"]), number(p["get_s"]))
        for p in points
        if a <= number(p["file_s"]) < b
    )
    if len(pairs) < 3:
        raise ValueError("Fewer than three audio anchors")
    x, y = np.array(pairs).T
    if (np.diff(x) <= 0).any() or np.diff([a, *x, b]).max() > MAX_GAP:
        raise ValueError("Duplicate or sparse audio anchors")
    if (abs(np.diff(y - x)) > jump_limit(np.diff(x))).any():
        raise ValueError("Timing jump inside clip")
    slope, intercept = np.polyfit(x, y, 1)
    error = max(abs(y - (slope * x + intercept)))
    if not 0.95 < slope < 1.05 or error > 0.125:
        raise ValueError(
            f"Check for edits or drift (slope {slope:.6f}, worst error {error:.3f}s)"
        )
    return (
        slope * lo + intercept,
        slope * hi + intercept,
        {"anchors": len(x), "maxResidual": round(float(error), 4)},
    )


def build(rows, edits, anchors, web=False):
    clips = []
    ids = set()
    for edit in edits:
        key, source = edit["id"], edit["source"]
        if not re.fullmatch(r"[a-z0-9-]+", key) or key in ids:
            raise ValueError(f"Invalid or duplicate clip {key}")
        ids.add(key)
        row = rows[source]
        lo, hi = number(edit["in_s"]), number(edit["out_s"])
        first = number(row["video_start_s"])
        last = first + number(row["video_duration_s"])
        if not first <= lo < hi <= last:
            raise ValueError(f"{key} outside source")
        if edit["status"] not in ("draft", "approved") or not edit["evidence"].strip():
            raise ValueError(f"{key} needs status and evidence")
        if edit["stream"]:
            if edit["get_start_s"] or edit["get_end_s"]:
                raise ValueError(f"{key} mixes audio and manual timing")
            streams = row["audio"].split("|") if row["audio"] else []
            if edit["stream"] not in {str(i) for i in range(len(streams))}:
                raise ValueError(f"{key} invalid stream")
            points = [
                p
                for p in anchors
                if p["source"] == source and p["stream"] == edit["stream"]
            ]
            try:
                interval = None
                if edit["fit_in_s"] or edit["fit_out_s"]:
                    interval = number(edit["fit_in_s"]), number(edit["fit_out_s"])
                    if not first <= interval[0] < interval[1] <= last:
                        raise ValueError("Fit outside source")
                start, end, quality = fit(points, lo, hi, interval)
            except ValueError as e:
                raise ValueError(f"{key}: {e}") from e
        else:
            if edit["fit_in_s"] or edit["fit_out_s"]:
                raise ValueError(f"{key} manual timing with audio interval")
            start, end = number(edit["get_start_s"]), number(edit["get_end_s"])
            quality = {}
        start, end = round(float(start), 6), round(float(end), 6)
        if start >= end:
            raise ValueError(f"{key} has nonpositive GET duration")
        duration = round(end - start, 6)
        clip = {
            "id": key,
            "title": edit["title"],
            "start": start,
            "end": end,
            "duration": duration,
            "rate": round((hi - lo) / duration, 10),
            "offset": lo,
        }
        if web:
            if edit["status"] != "approved":
                continue
            file = edit["web_file"]
            if not re.fullmatch(r"A15/[a-zA-Z0-9_/-]+\.mp4", file) or "//" in file:
                raise ValueError(f"{key} needs a relative A15/*.mp4 path")
            clip.update(file=file, offset=number(edit["web_offset_s"]))
            if edit.get("simulation") == "1":
                clip["simulation"] = True
            if clip["offset"] < 0:
                raise ValueError(f"{key} negative web offset")
        else:
            clip.update(source=source, status=edit["status"], **quality)
        clips.append(clip)
    if not clips:
        raise ValueError("No eligible clips")
    return {
        "version": 1,
        "getZeroUtc": "1971-07-26T13:34:00Z",
        **({"baseUrl": "https://video.apolloinrealtime.org/"} if web else {}),
        "muted": True,
        "clips": sorted(clips, key=lambda c: (c["start"], c["id"])),
    }


def active(index, get):
    """Reference seek calculation. Always evaluate every active ID, including on backward seeks."""
    return {
        c["id"]: c["offset"] + (get - c["start"]) * c["rate"]
        for c in index["clips"]
        if c["start"] <= get < c["end"]
    }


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
