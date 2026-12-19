"""Fit continuous takes and assemble simultaneous film and video clips."""

from itertools import pairwise
import math
import re

import numpy as np

MAX_GAP = 20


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


def build(rows, edits, anchors, *, mission, get_zero_utc, web=False):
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
            if not re.fullmatch(rf"{mission.prefix}/[a-zA-Z0-9_/-]+\.mp4", file) or "//" in file:
                raise ValueError(f"{key} needs a relative {mission.prefix}/*.mp4 path")
            clip.update(file=file.removeprefix(f"{mission.prefix}/"), offset=number(edit["web_offset_s"]))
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
        "getZeroUtc": get_zero_utc,
        **({"baseUrl": f"https://media.apolloinrealtime.org/{mission.prefix}/video/"} if web else {}),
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
