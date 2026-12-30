"""Build Apollo 15 static mission indexes, MOCR transcripts and activity."""
import argparse
import csv
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from _mission import APOLLO, START, END
from airt import transcripts
from airt.transcripts import Recording, export_activity, get_time, write
from tail105 import Clock, PLAN, ZERO, delivery

MISSION = APOLLO.data
CHANNELS = sorted(set(range(1, 61)) - {1, 31})
MEMBER = "A15_all_channels.txt"


# Last minute of sustained transcript activity before the outgoing reel
# falls quiet while its successor is recording. See README.md for the census.
LAST_ACTIVE_MINUTE = {
    "T510076": 1280, "T510080": 3281, "T510082": 4219, "T510084": 4845,
    "T510086": 6219, "T510087": 6122, "T510088": 7122, "T510089": 7221,
    "T510090": 8125, "T510092": 8748, "T510095": 10124, "T510097": 10930,
    "T510098": 11722, "T510099": 11859, "T510100": 12712, "T510102": 13659,
    "T510103": 13873, "T510106": 15652,
}


def handovers(ranges):
    """End quiet tails without moving any source file's GET origin."""
    upcoming = {}
    adjusted = []
    for recording in reversed(ranges):
        minute = LAST_ACTIVE_MINUTE.get(recording.tape)
        successor = upcoming.get(recording.channel)
        if recording.tape == "T510105":
            # Both reels are live at 247:47:15. Keep CH14 through the end
            # of the programme since the next reel has no left CAPCOM.
            overlap = successor and successor.tape == "T510107" and successor.start <= 892035
            recording = replace(recording, end=min(recording.end, 892035 if overlap else 892068))
        if minute is not None and recording.end > minute * 60:
            # Switch while both reels carry speech. For absent tracks keep
            # the last active minute, then expose a gap to the next reel.
            end = (minute + 1) * 60
            if successor and successor.tape != recording.tape and successor.start <= minute * 60:
                end = minute * 60
            recording = replace(recording, end=min(recording.end, end))
        adjusted.append(recording)
        upcoming[recording.channel] = recording
    return adjusted[::-1]


def placement(directory):
    raw = (directory / "plan.json").read_bytes()
    plan = json.loads(raw)
    segments = plan["get_placement"]["segments"]
    # A few tapes have a GET discontinuity within the recording. Their
    # segment boundaries are in source time, so apply the shared retime map.
    edges = [float("-inf")]
    if len(segments) > 1:
        timing = (directory / "timing_map.npz").read_bytes()
        if sha256(timing).hexdigest() != plan["artifacts"]["timing_map.npz"]:
            raise ValueError(f"Wrong timing map for {directory}")
        with np.load(directory / "timing_map.npz") as data:
            edges.extend(np.interp([s["tape_start_s"] for s in segments[1:]],
                                   data["input_seconds"], data["output_seconds"]))
    edges.append(float("inf"))
    return sha256(raw).hexdigest(), list(zip(edges, edges[1:], segments))


def recordings(final, metadata):
    with (final / "tape_channel_key.tsv").open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source, delimiter="\t"))
    plans = {}
    result = []
    for row in rows:
        if row["mapped_track"] == "No track" or row["mapped_channel_name"] == "IRIG":
            continue
        tape, bank = row["tape"], row["head"]
        channel = int(row["mapped_track"][2:]) + (30 if bank.startswith("HR2") else 0)
        wav = final / row["final_wav"]
        record = json.loads((wav.parent / "source_retime.json").read_bytes())
        if tape not in plans:
            plans[tape] = placement(metadata / tape / "timing")
        digest, segments = plans[tape]
        shared = record["shared_plan"]
        if digest != shared["sha256"] or not wav.is_file() or record["status"] != "complete":
            raise ValueError(f"Check delivery and plan for {wav}")
        origin = shared["output_start_seconds"]
        if tape == "A15_T510105":
            if digest != PLAN or len(segments) != 1 or segments[0][2]["get_equals_output_plus_s"] != ZERO:
                raise ValueError("Unexpected T510105 placement")
            delivery(wav)
        for left, right, segment in segments:
            begin = max(origin, left)
            end = min(origin + record["output_duration_seconds"], right)
            shift = segment["get_equals_output_plus_s"]
            if begin < end:
                result.append(Recording(tape.removeprefix("A15_"), bank, channel,
                                        begin + shift, end + shift, begin - origin,
                                        wav.parent / "timed_transcript.tsv"))
    if {r.channel for r in result} != set(CHANNELS):
        raise ValueError("Unexpected Apollo 15 channel coverage")
    return handovers(sorted(result, key=lambda r: (r.start, r.channel)))


def indexes(public, ranges):
    commentary = (MISSION / "indexes/commentaryData.csv").read_text(encoding="utf-8")
    write(public / "indexes/commentaryData.csv", commentary)
    for name in ("TOCData.csv", "missionStagesData.csv", "crewStatusData.csv",
                 "telemetryData.csv", "orbitData.csv"):
        text = (MISSION / "indexes" / name).read_text(encoding="utf-8")
        write(public / "indexes" / name, text.replace("-001:30:00|", get_time(START) + "|", 1))
    write(public / "MOCRviz/data/tape_ranges.csv", "".join(r.line() for r in ranges))


def transcribe(channel, ranges, media, activity):
    clock = None

    def adjust(recording, start, end):
        nonlocal clock
        if recording.tape == "T510105":
            if clock is None:
                clock = Clock()
            if end > ZERO + clock.first:
                return ZERO + clock.convert(np.array([start, end]) - ZERO)
        return start, end

    return transcripts.transcribe(channel, ranges, media, activity, start_get=START, adjust=adjust)


def transcript_zip(media):
    transcripts.transcript_zip(media, APOLLO, CHANNELS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", type=Path, default=Path("D:/Apollo_15_30-Track/final"))
    parser.add_argument("--metadata", type=Path,
                        default=Path("F:/30-track-processing-metadata/Apollo_15/tapes"))
    parser.add_argument("--public", type=Path, default=APOLLO.public)
    parser.add_argument("--media", type=Path,
                        default=APOLLO.media / "MOCR_audio")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--indexes-only", action="store_true")
    mode.add_argument("--zip-only", action="store_true", help="Merge already staged transcripts")
    args = parser.parse_args()
    if args.zip_only:
        transcript_zip(args.media)
        return
    ranges = recordings(args.final, args.metadata)
    indexes(args.public, ranges)
    print(f"Wrote {len(ranges)} ranges", flush=True)
    if args.indexes_only:
        return
    activity = np.zeros((END - START + 1, 61), dtype=bool)
    for channel in CHANNELS:
        count = transcribe(channel, [r for r in ranges if r.channel == channel], args.media, activity)
        print(f"CH{channel}: {count} utterances", flush=True)
    export_activity(args.media, activity)
    transcript_zip(args.media)


if __name__ == "__main__":
    main()
