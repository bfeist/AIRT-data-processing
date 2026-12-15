"""Build Apollo 15 static mission indexes, MOCR transcripts and activity."""
import argparse
import csv
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from heapq import merge
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from math import ceil, floor
from pathlib import Path
import re

import numpy as np
from tail105 import Clock, PLAN, ZERO, delivery

REPO = Path(__file__).resolve().parents[2]
MISSION = REPO / "MISSION_DATA/15"
START, END = -43667, 1069165  # nearest whole GET seconds in historical_delivery.tsv
# Both timed_transcript.tsv clocks round independently to four decimal places.
CLOCK_TOLERANCE = 0.00011
CHANNELS = sorted(set(range(1, 61)) - {1, 31})
MEMBER = "A15_all_channels.txt"


def get_time(seconds):
    hours, remainder = divmod(abs(seconds), 3600)
    minutes, seconds_part = divmod(remainder, 60)
    prefix = f"-{hours:02}" if seconds < 0 else f"{hours:03}"
    return f"{prefix}:{minutes:02}:{seconds_part:02}"


@dataclass(frozen=True)
class Recording:
    tape: str
    bank: str
    channel: int
    start: float
    end: float
    offset: float
    transcript: Path

    def line(self):
        return (f"{self.tape}|{self.bank}|{get_time(round(self.start))}|"
                f"{get_time(round(self.end))}|{self.channel}|{self.start:.6f}|"
                f"{self.end:.6f}|{self.offset:.6f}\n")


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


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(text, encoding="utf-8", newline="\n")
    try:
        temp.replace(path)
    except PermissionError:
        # Some SMB shares permit direct writes but refuse rename-over.
        if not path.is_file():
            raise
        path.write_text(text, encoding="utf-8", newline="\n")
        temp.unlink()


def indexes(public, ranges):
    for name in ("TOCData.csv", "missionStagesData.csv", "crewStatusData.csv"):
        text = (MISSION / "indexes" / name).read_text(encoding="utf-8")
        write(public / "indexes" / name, text.replace("-001:30:00|", get_time(START) + "|", 1))
    write(public / "MOCRviz/data/tape_ranges.csv", "".join(r.line() for r in ranges))


def segments(path):
    # Scan for segment records in bytes before decoding. Word records
    # account for most of the 7 GB of timed transcript files.
    raw = path.read_bytes()
    header = raw[:raw.index(b"\n")].decode("utf-8-sig").strip().split("\t")
    records = (m[1].decode("utf-8") for m in re.finditer(rb"\n(segment\t[^\n]*)", raw))
    for row in csv.DictReader(records, fieldnames=header, delimiter="\t"):
        text = " ".join(row["text"].split())
        # Some pre-roll segments fall outside the measured GET map.
        if text and row["get_start_s"] and row["get_end_s"]:
            yield float(row["start_s"]), float(row["get_start_s"]), float(row["get_end_s"]), text


def transcribe(channel, ranges, media, activity):
    # Mirror the site's first-match rule where successive reels overlap.
    lines = []
    previous = float("-inf")
    for recording in ranges:
        clock = Clock() if recording.tape == "T510105" else None
        left = max(previous, recording.start)
        right = recording.end
        previous = max(previous, right)
        for file_start, start, end, text in segments(recording.transcript):
            # During a backward clock jump two segments in the same file
            # overlap in GET. Only use speech from the selected segment.
            if abs(start - file_start - (recording.start - recording.offset)) > CLOCK_TOLERANCE:
                continue
            if clock is not None and end > ZERO + clock.first:
                start, end = ZERO + clock.convert(np.array([start, end]) - ZERO)
            if left <= start < right:
                second = max(START, floor(start))
                lines.append((second, text))
                stop = min(END + 1, ceil(min(end, right)))
                activity[second - START:stop - START, channel] = True
    lines.sort(key=lambda line: line[0])
    write(media / f"transcripts/CH{channel}_transcript.txt",
          "".join(f"{get_time(s).replace(':', '')}|{text}\n" for s, text in lines))
    return len(lines)


def export_activity(media, activity):
    for start in range(0, len(activity), 1000):
        rows = [row.nonzero()[0].tolist() for row in activity[start:start + 1000]]
        stop = start + len(rows) - 1
        write(media / f"tape_activity/tape_activity_{start}-{stop}.json",
              json.dumps(rows, separators=(",", ":")) + "\n")


def channel_lines(path, channel):
    previous = None
    with path.open("rb", buffering=256 * 1024) as source:
        for line in source:
            stamp, _, text = line.partition(b"|")
            if not text.strip() or not line.endswith(b"\n") or len(stamp) != 7:
                raise ValueError(f"Invalid transcript line in {path}")
            key = int(stamp)
            if previous is not None and key < previous:
                raise ValueError(f"Unsorted transcript: {path}")
            previous = key
            yield (key, channel), stamp, text
    if previous is None:
        raise ValueError(f"Empty transcript: {path}")


def transcript_zip(media):
    """Interleave sorted channels without loading the whole transcript into memory."""
    folder = media / "transcripts"
    target = folder / "A15_allChannelsTranscript.zip"
    streams = [channel_lines(folder / f"CH{ch}_transcript.txt", ch) for ch in CHANNELS]
    labels = {ch: f"|CH{ch}|".encode() for ch in CHANNELS}
    utterances = words = size = 0
    with TemporaryDirectory() as temporary:
        archive = Path(temporary) / target.name
        with ZipFile(archive, "w") as z:
            member = ZipInfo(MEMBER)
            member.compress_type = ZIP_DEFLATED
            with z.open(member, "w") as dest:
                buffer = bytearray()
                for (_, channel), stamp, text in merge(*streams, key=lambda row: row[0]):
                    buffer.extend(stamp + labels[channel] + text)
                    utterances += 1
                    words += len(text.decode("utf-8").split())
                    if len(buffer) >= 1024 * 1024:
                        dest.write(buffer)
                        buffer.clear()
                dest.write(buffer)
            size = member.file_size
        with ZipFile(archive) as z:
            if z.testzip() is not None:
                raise ValueError("Corrupt transcript ZIP")
        data = archive.read_bytes()
        target.write_bytes(data)
        if target.read_bytes() != data:
            raise ValueError(f"Staged ZIP verification failed: {target}")
    print(f"{target}: {utterances} utterances, {words} words, {size} text bytes, {len(data)} ZIP bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", type=Path, default=Path("D:/Apollo_15_30-Track/final"))
    parser.add_argument("--metadata", type=Path,
                        default=Path("F:/30-track-processing-metadata/Apollo_15/tapes"))
    parser.add_argument("--public", type=Path, default=REPO.parent / "AiRT2/public/15")
    parser.add_argument("--media", type=Path,
                        default=Path("N:/Projects/Apollo/media.apolloinrealtime.org/A15/MOCR_audio"))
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
