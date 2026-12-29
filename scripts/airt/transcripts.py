"""Export already placed recordings, speech activity and a deterministic transcript ZIP."""

import csv
from hashlib import sha256
from dataclasses import dataclass
from heapq import merge
import json
from math import ceil, floor
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

# Both timed_transcript.tsv clocks round independently to four decimal places.
CLOCK_TOLERANCE = 0.00011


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


def edition_root(final, tape):
    # The delivery trees (including historical Apollo 15) are read-only.
    mission = final.parent
    return mission.parent / "30-track-transcript-editions" / mission.name / tape


def selected_transcript(path):
    """Use only a fully published 06b edition bound to this exact base TSV."""
    raw = path.read_bytes()
    if path.name != "timed_transcript.tsv" or path.parent.parent.parent.name != "final":
        return raw
    channel, tape = path.parent.name, path.parents[1].name
    root = edition_root(path.parents[2], tape)
    active = root / "active.json"
    if not active.is_file():
        return raw
    selection = json.loads(active.read_bytes())
    version = selection["version"]
    if not re.fullmatch(r"[a-z0-9-]+", version):
        raise ValueError(f"Invalid edition at {active}")
    entry = selection["channels"][channel]
    if sha256(raw).hexdigest() != entry["base"]:
        raise ValueError(f"Changed transcript base {path}")
    if entry.get("native"):
        return raw
    corrected = (root / version / channel / path.name).read_bytes()
    if sha256(corrected).hexdigest() != entry["corrected"]:
        raise ValueError(f"Changed transcript edition for {path}")
    return corrected


def segments(path):
    # Scan for segment records in bytes before decoding. Word records
    # account for most of the 7 GB of timed transcript files.
    raw = selected_transcript(path)
    header = raw[:raw.index(b"\n")].decode("utf-8-sig").strip().split("\t")
    records = (m[1].decode("utf-8") for m in re.finditer(rb"\n(segment\t[^\n]*)", raw))
    for row in csv.DictReader(records, fieldnames=header, delimiter="\t"):
        text = " ".join(row["text"].split())
        # Some pre-roll segments fall outside the measured GET map.
        if text and row["get_start_s"] and row["get_end_s"]:
            yield float(row["start_s"]), float(row["get_start_s"]), float(row["get_end_s"]), text


def transcribe(channel, ranges, media, activity, *, start_get, adjust=None):
    # Mirror the site's first-match rule where successive reels overlap.
    lines = []
    previous = float("-inf")
    for recording in ranges:
        left = max(previous, recording.start)
        right = recording.end
        previous = max(previous, right)
        for file_start, start, end, text in segments(recording.transcript):
            # During a backward clock jump two segments in the same file
            # overlap in GET. Only use speech from the selected segment.
            if abs(start - file_start - (recording.start - recording.offset)) > CLOCK_TOLERANCE:
                continue
            if adjust is not None:
                start, end = adjust(recording, start, end)
            if left <= start < right and end > start_get and start < start_get + len(activity):
                second = max(start_get, floor(start))
                lines.append((second, text))
                stop = min(start_get + len(activity), ceil(min(end, right)))
                activity[second - start_get:stop - start_get, channel] = True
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


def transcript_zip(media, mission, channels):
    """Interleave sorted channels without loading the whole transcript into memory."""
    channels = list(channels)
    if not channels or len(set(channels)) != len(channels):
        raise ValueError("Expected a nonempty list of distinct channels")
    folder = media / "transcripts"
    target = folder / f"{mission.prefix}_allChannelsTranscript.zip"
    streams = [channel_lines(folder / f"CH{ch}_transcript.txt", ch) for ch in channels]
    labels = {ch: f"|CH{ch}|".encode() for ch in channels}
    utterances = words = size = 0
    with TemporaryDirectory() as temporary:
        archive = Path(temporary) / target.name
        with ZipFile(archive, "w") as z:
            member = ZipInfo(f"{mission.prefix}_all_channels.txt")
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
