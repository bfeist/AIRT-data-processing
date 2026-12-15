"""Stage Apollo 15 web audio from the mapped, normalized stage-08 deliveries.

Run from the processing repository with uv run python scripts/airt15/media.py.
Requires FFmpeg with libmp3lame and ffprobe on PATH. One sequential reader
feeds bounded encoders (allow ~1 GB of RAM per worker). Safe to resume.
"""

import argparse
import concurrent.futures as futures
import csv
from datetime import datetime
from pathlib import Path
import re
import struct
import subprocess
import wave

import numpy as np
from tail105 import delivery

SOURCE = Path("D:/Apollo_15_30-Track/final")
OUTPUT = Path("N:/Projects/Apollo/media.apolloinrealtime.org/A15/MOCR_audio")
RATE = 8000
ZOOM = 512


def channels(source):
    """Use the same tape key as indexes.py, retaining the per-bank track number."""
    paths = {}
    with (source / "tape_channel_key.tsv").open(encoding="utf-8-sig", newline="") as table:
        for row in csv.DictReader(table, delimiter="\t"):
            track = row["mapped_track"]
            if track == "No track" or row["mapped_channel_name"] == "IRIG":
                continue
            wav = source / row["final_wav"]
            tape = row["tape"].removeprefix("A15_")
            key = tape, int(track.removeprefix("CH"))
            if (not re.fullmatch(r"T\d+", tape) or key in paths or not 1 <= key[1] <= 30
                    or not wav.name.startswith(f"A15_{tape}_{track}_")):
                raise ValueError(f"Invalid or duplicate track: {wav}")
            paths[key] = wav
    return paths


def waveform_header(pixels):
    """BBC waveform-data v1 mono, signed 8-bit min/max per 512 samples."""
    return struct.pack("<5I", 1, 1, RATE, ZOOM, pixels)


def waveform(data):
    samples = np.frombuffer(data, dtype="<i2")
    count, remainder = divmod(samples.size, ZOOM)
    blocks = samples[:count * ZOOM].reshape(count, ZOOM)
    peaks = np.empty((count + bool(remainder), 2), dtype=np.int8)
    peaks[:count, 0] = blocks.min(axis=1) >> 8
    peaks[:count, 1] = blocks.max(axis=1) >> 8
    if remainder:
        last = samples[-remainder:]
        peaks[count] = last.min() >> 8, last.max() >> 8
    return waveform_header(len(peaks)) + peaks.tobytes()


def current(path, frames, mp3, dat):
    """Check the input timestamp, CBR length and binary waveform geometry."""
    pixels = (frames + ZOOM - 1) // ZOOM
    modified = path.stat().st_mtime_ns
    try:
        audio = mp3.stat()
        peaks = dat.stat()
        if modified > min(audio.st_mtime_ns, peaks.st_mtime_ns):
            return False
        # 16 kbit/s plus a few frames for the gapless header and encoder delays.
        if not 0 <= audio.st_size - frames * 2000 / RATE <= 2048:
            return False
        with dat.open("rb") as f:
            return peaks.st_size == 20 + pixels * 2 and f.read(20) == waveform_header(pixels)
    except FileNotFoundError:
        return False


def encode(samples, mp3, dat):
    temp = mp3.with_suffix(".part.mp3")
    wave_temp = dat.with_suffix(".part.dat")
    dat.parent.mkdir(parents=True, exist_ok=True)
    wave_temp.write_bytes(waveform(samples))
    subprocess.run([
        "ffmpeg", "-v", "error", "-xerror", "-y", "-filter_threads", "1",
        "-threads", "1", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "pipe:0",
        "-c:a", "libmp3lame", "-compression_level", "7", "-b:a", "16k", str(temp),
    ], input=samples, check=True)
    duration = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "stream=duration",
        "-of", "csv=p=0", str(temp),
    ])
    if abs(float(duration) - len(samples) / (2 * RATE)) > 0.25:
        raise ValueError(f"MP3 duration mismatch for {mp3}")
    temp.replace(mp3)
    wave_temp.replace(dat)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", type=Path, default=SOURCE)
    parser.add_argument("--media", type=Path, default=OUTPUT)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--tape", help="Only one tape, e.g. T510073")
    parser.add_argument("--channel", type=int, help="Mapped track within its bank (1..30)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--force", action="store_true", help="Rebuild even current pairs")
    mode.add_argument("--check", action="store_true", help="Check pairs without encoding")
    args = parser.parse_args()
    jobs = [
        (tape, channel, delivery(path)) for (tape, channel), path in channels(args.final).items()
        if args.tape in (None, tape) and args.channel in (None, channel)
    ]
    if not jobs:
        parser.error("No matching channels")
    jobs.sort(key=lambda job: (job[0], job[1] not in (8, 14, 15, 20), job[1]))
    pending = {}
    failures = []

    def report():
        done, _ = futures.wait(pending, return_when=futures.FIRST_COMPLETED)
        for task in done:
            name = pending.pop(task)
            error = task.exception()
            if error:
                failures.append(name)
            print(datetime.now().isoformat(timespec="seconds"), name, error or "OK", flush=True)

    print(f"{len(jobs)} recordings -> {args.media}", flush=True)
    with futures.ThreadPoolExecutor(args.workers) as pool:
        for index, (tape, channel, path) in enumerate(jobs, 1):
            base = f"A15_{tape}_CH{channel}"
            mp3 = args.media / tape / (base + ".mp3")
            dat = mp3.parent / "audiowaveform_512" / (base + ".dat")
            with wave.open(str(path), "rb") as reader:
                frames = reader.getnframes()
                if (reader.getnchannels(), reader.getsampwidth(), reader.getframerate()) != (1, 2, RATE):
                    raise ValueError(f"Expected mono PCM16 at 8 kHz for {path}")
                if not args.force and current(path, frames, mp3, dat):
                    continue
                if args.check:
                    failures.append(base)
                    continue
                while len(pending) >= args.workers:
                    report()
                samples = reader.readframes(frames)
                if len(samples) != frames * 2 or not frames:
                    raise ValueError(f"Missing samples for {path}")
                pending[pool.submit(encode, samples, mp3, dat)] = f"{index}/{len(jobs)} {base}"
                del samples
        while pending:
            report()
    if failures:
        raise SystemExit(f"Failed or stale recordings: {failures}")
    print("Complete", flush=True)


if __name__ == "__main__":
    main()
