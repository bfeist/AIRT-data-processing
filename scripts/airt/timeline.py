"""Resolve a reviewed set of playback choices on a signed GET timeline."""

from dataclasses import dataclass, replace
from itertools import pairwise
from math import isfinite


def get(value):
    h, m, s = map(float, value.lstrip("-").split(":"))
    return (-1 if value.startswith("-") else 1) * (3600 * h + 60 * m + s)


@dataclass(frozen=True)
class Clip:
    start: float
    end: float
    offset: float
    file: str
    kind: str = "sg"
    channel: int = 0
    priority: int = 3
    timing: str = "transcript"

    def at(self, g):
        return self.offset + (g - self.start)

    def trim(self, lo, hi):
        a, b = max(lo, self.start), min(hi, self.end)
        if b > a:
            yield replace(self, start=a, end=b, offset=self.at(a))


def resolve(clips, start, end):
    """Earlier reel wins ties. Preserve the source offset when another clip interrupts it."""
    ordered = sorted(clips, key=lambda x: (x.priority, x.start))
    cuts = sorted(
        {start, end, *(t for x in ordered for t in (x.start, x.end) if start < t < end)}
    )
    result = []
    for lo, hi in pairwise(cuts):
        row = next((x for x in ordered if x.start <= lo and hi <= x.end), None)
        if row is None:
            continue
        prev = result[-1] if result else None
        if (
            prev
            and prev.file == row.file
            and prev.end == lo
            and prev.timing == row.timing
            and prev.kind == row.kind and prev.channel == row.channel
            and abs(prev.at(lo) - row.at(lo)) < 0.0005
        ):
            result[-1] = replace(prev, end=hi)
        else:
            result.append(replace(row, start=lo, end=hi, offset=row.at(lo)))
    return result


def build_manifest(clips, *, start, end, get_zero_utc, min_duration=0):
    """Keep gaps uncovered. Only suppress short starts when the edition requests it."""
    if not all(map(isfinite, (start, end, min_duration))) or start >= end or min_duration < 0:
        raise ValueError("Invalid playback bounds or minimum duration")
    timeline = []
    for r in resolve(clips, start, end):
        a, b = round(r.start, 3), round(r.end, 3)
        if b <= a or b - a < min_duration:
            continue
        entry = {
            "start": a,
            "end": b,
            "file": r.file,
            "offset": round(r.offset, 3),
            "kind": r.kind,
            "timing": r.timing,
        }
        if r.channel:
            entry["channel"] = r.channel
        timeline.append(entry)
    return {
        "version": 1,
        "getZeroUtc": get_zero_utc,
        "start": start,
        "end": end,
        "segments": timeline,
    }
