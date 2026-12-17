"""Build one non-overlapping Apollo 15 background audio edit in signed GET seconds."""

import csv
import json
from dataclasses import replace
from itertools import pairwise

from _mission import START, END, GET_ZERO_UTC
from airt import timeline
from airt.timeline import Clip, get
from sg_media import CATALOG, filename
from sg_replay import DRIFT, HERE, output_time

VOICE = HERE / "MISSION_DATA/15/catalog/nara_voice/nara_voice_offsets.json"


def table(path):
    with path.open(encoding="utf-8-sig") as f:
        yield from csv.DictReader(f, delimiter="\t")


def replay_clips():
    for row in table(CATALOG / "replays.tsv"):
        a, b, start = map(
            float, (row["file_start_s"], row["file_end_s"], row["get_start_s"])
        )
        yield Clip(
            start,
            start + b - a,
            a,
            "SG_audio/" + filename(row["reel"] + "-AAA"),
            priority=0,
            timing="replay",
        )


def ia_clips(durations):
    edits = list(table(CATALOG / "edits.tsv"))
    edges = {int(x["reel"]): x for x in table(CATALOG / "edges.tsv")}
    maps = json.loads(DRIFT.read_text())["reels"] + list(
        json.loads((CATALOG / "late_maps.json").read_text()).values()
    )
    for reel in maps:
        tape = reel["reel"]
        number = int(tape[:3])
        if not reel["segments"] or number in (583, 586):
            continue
        path = "SG_audio/" + filename(tape)
        duration = durations[path]

        # Original seconds only identify cuts. File time follows the delivered rate correction.
        def u(t, reel=reel, duration=duration):
            return (
                min(duration, output_time(reel, float(t))) if t != "end" else duration
            )

        base = [(u(s["source_start_s"]), s["constant_s"]) for s in reel["segments"]]
        changes = [
            (u(x["from_s"]), u(x["to_s"]), x["place"])
            for x in edits
            if x["reel"] == tape[:3]
        ]
        if any(a >= b for a, b, _ in changes) or any(
            p[1] > q[0] for p, q in pairwise(changes)
        ):
            raise ValueError(f"Bad edit boundaries for {tape}")
        points = {0, duration, *(a for a, _ in base)}
        for a, b, _ in changes:
            points.update([a, b])
        for a, b in pairwise(sorted(points)):
            i = max(i for i, (x, _) in enumerate(base) if x <= a)
            c = base[i][1]
            timing = "transcript"
            for x, y, place in changes:
                if x <= a < y:
                    if place == "omit":
                        c = None
                    elif place.startswith("s"):
                        c = base[int(place[1:])][1]
                    else:
                        c = get(place) - x
                        timing = "pao-minute"
            if c is None:
                continue
            if number in edges:
                a = max(a, float(edges[number]["first_s"]))
                b = min(b, float(edges[number]["last_s"]))
                if a >= b:
                    continue
            row = Clip(a + c, b + c, a, path, timing=timing)
            if number == 540:
                # The dedicated launch feed is cleaner here. Earlier countdown
                # announcements on 540 are condensed, so use the time-coded mix there.
                yield from replace(row, priority=1).trim(-180, 1230)
                yield from row.trim(3.75 * 3600, END)
            elif number == 582:
                yield from row.trim(START, 190 * 3600)
            else:
                yield row


def nara_clips(audio, durations):
    voice = json.loads(VOICE.read_text())["tapes"]
    rows = list(table(audio / "nara_retimed/segments.tsv"))
    for i, r in enumerate(rows):
        tape = r["tape"][-7:]
        path = "SG_audio/" + filename(tape)
        c = get(r["get_start"]) - float(r["file_start_s"])
        a = get(r["get_start"]) + float(r["untimed_before_s"])
        b = min(c + durations[path], get(r["get_end"])) - float(r["untimed_after_s"])
        # Where time-coded regions overlap, switch midway through the overlap.
        if i:
            prev = rows[i - 1]
            a = max(a, (a + get(prev["get_end"]) - float(prev["untimed_after_s"])) / 2)
        if i + 1 < len(rows):
            nxt = rows[i + 1]
            b = min(b, (b + get(nxt["get_start"]) + float(nxt["untimed_before_s"])) / 2)
        # The 651 mix repeats the wake-up 169 s late. 652 carries the
        # direct call at TEC 261:31:34. Switch before the wake-up music.
        if tape == "651-AAA":
            b = get("261:28:00")
        elif tape == "652-AAA":
            a = get("261:28:00") + 0.001
        v = voice[tape]
        intervals = v.get("intervals", [])
        cuts = {a, b}
        for iv in intervals:
            cuts.update(t for t in (iv["get_from_s"], iv["get_to_s"]) if a < t < b)
        for x, y in pairwise(sorted(cuts)):
            lag = next(
                (
                    iv["voice_late_s"]
                    for iv in intervals
                    if iv["get_from_s"] <= x < iv["get_to_s"]
                ),
                v["voice_late_s"],
            )
            row = Clip(
                x - (lag or 0),
                y - (lag or 0),
                x - c,
                path,
                priority=2,
                timing="irig" if lag is not None else "irig-unresolved-row",
            )
            if tape == "608-AAA":
                yield from row.trim(START, 3.75 * 3600)
            elif tape == "640-AAA":
                # PAO 554 mixes earlier calls over live traffic. Use clean IA
                # at transmission GET and the headset in the intervening gaps.
                yield from row.trim(190 * 3600, 695100)
                yield from row.trim(696886, END)
            elif tape == "644-AAA":
                # PAO 609 re-broadcasts the briefing calls at 218:59.
                yield from row.trim(START, get("218:58:58"))
                yield from row.trim(get("219:04:16"), END)
            else:
                yield from row.trim(190 * 3600, END)


def fallback(ranges):
    for line in ranges.read_text().splitlines():
        tape, _, _, _, channel, a, b, offset = line.split("|")
        if channel in ("15", "14"):
            path = f"MOCR_audio/{tape}/A15_{tape}_CH{channel}.mp3"
            clip = Clip(
                float(a),
                float(b),
                float(offset),
                path,
                "capcom",
                int(channel),
                5 if channel == "15" else 6,
                "mocr",
            )
            if channel == "15":
                # CH15 carries the PAO repeat here. CH14 carries the live call at 109:58.
                yield from clip.trim(START, get("110:00:00"))
                yield from clip.trim(get("110:02:00"), END)
            else:
                yield clip


def resolve(clips, start=START, end=END):
    return timeline.resolve(clips, start, end)


def manifest(audio, durations, ranges):
    from sg_goss import clips as goss_clips
    from sg_nara_programme import clips as programme_clips

    clips = [
        *replay_clips(),
        *goss_clips(),
        *programme_clips(),
        *ia_clips(durations),
        *nara_clips(audio, durations),
        *fallback(ranges),
    ]
    # Avoid transient decoder starts for rounding and head-row gaps.
    return timeline.build_manifest(clips, start=START, end=END, get_zero_utc=GET_ZERO_UTC,
                                   min_duration=1)
