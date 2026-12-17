"""Prepare mono SG caches, encode verified MP3s and validate playback bounds."""

import hashlib
import json
from math import isfinite
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np


def prepare(item, cache):
    tape, wav, duration = item
    if not tape or Path(tape).name != tape or not isfinite(duration) or duration <= 0:
        raise ValueError(f"Invalid recording or duration for {wav}")
    cache.mkdir(parents=True, exist_ok=True)
    pcm = cache / (tape + ".s16")
    if not pcm.exists() or pcm.stat().st_mtime_ns < wav.stat().st_mtime_ns:
        temp = pcm.with_suffix(".part")
        # Stage one large sequential read at a time on the archive.
        with TemporaryDirectory(dir=cache) as tmp:
            local = Path(tmp) / wav.name
            shutil.copyfile(wav, local)
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-xerror",
                    "-y",
                    "-filter_threads",
                    "1",
                    "-threads",
                    "1",
                    "-i",
                    str(local),
                    "-ar",
                    "8000",
                    "-ac",
                    "1",
                    "-f",
                    "s16le",
                    str(temp),
                ],
                check=True,
            )
            if abs(temp.stat().st_size / 16000 - duration) > 0.002:
                raise ValueError(f"Duration mismatch for {wav}")
            temp.replace(pcm)
    if abs(pcm.stat().st_size / 16000 - duration) > 0.002:
        raise ValueError(f"Wrong PCM duration for {tape}")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def levels(pcm):
    # One gain per recording, with no gain riding in quiet intervals.
    x = np.memmap(pcm, mode="r", dtype="<i2")
    chunks = []
    for i in range(0, len(x), 8000000):
        y = x[i : i + 8000000]
        y = y[: len(y) // 2000 * 2000].astype("f").reshape(-1, 2000)
        chunks.append(np.mean(y * y, axis=1))
    level = 10 * np.log10(max(1, np.percentile(np.concatenate(chunks), 99)) / 32768**2)
    return round(float(np.clip(-17 - level, -12, 18)), 2)


def verify(mp3, duration):
    info = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-of",
                "json",
                str(mp3),
            ]
        )
    )["streams"]
    (stream,) = info
    if (
        stream["codec_name"],
        stream["sample_rate"],
        stream["channels"],
        stream["bit_rate"],
    ) != ("mp3", "8000", 1, "16000") or abs(
        float(stream["duration"]) - duration
    ) > 0.25:
        raise ValueError(f"Invalid MP3 {mp3}")
    if not 0 <= mp3.stat().st_size - duration * 2000 <= 2048:
        raise ValueError(f"Unexpected CBR size {mp3}")
    # Check every frame, including the gapless delay and padding at both ends.
    with subprocess.Popen(
        ["ffmpeg", "-v", "error", "-xerror", "-i", str(mp3), "-f", "s16le", "pipe:1"],
        stdout=subprocess.PIPE,
    ) as decoder:
        size = sum(len(b) for b in iter(lambda: decoder.stdout.read(1048576), b""))
        if decoder.wait() or not -0.002 <= size / 16000 - duration <= 0.072:
            raise ValueError(f"Decode length {size / 16000} vs {duration} for {mp3}")


def encode(pcm, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    duration = pcm.stat().st_size / 16000
    note = pcm.with_suffix(".receipt")
    if (
        note.exists()
        and note.stat().st_mtime_ns >= pcm.stat().st_mtime_ns
        and target.exists()
        and (saved := json.loads(note.read_text()))["file"] == target.name
        and saved["sha256"] == sha(target)
    ):
        return
    gain = levels(pcm)
    temp = pcm.with_suffix(".part.mp3")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-y",
            "-filter_threads",
            "1",
            "-threads",
            "1",
            "-f",
            "s16le",
            "-ar",
            "8000",
            "-ac",
            "1",
            "-i",
            str(pcm),
            "-af",
            f"volume={gain}dB,alimiter=limit=0.84:level=false:latency=true",
            "-c:a",
            "libmp3lame",
            "-compression_level",
            "7",
            "-b:a",
            "16k",
            str(temp),
        ],
        check=True,
    )
    verify(temp, duration)
    digest = sha(temp)
    transfer = target.with_suffix(".part")
    shutil.copyfile(temp, transfer)
    if sha(transfer) != digest:
        raise ValueError(f"Copy failed {target}")
    transfer.replace(target)
    temp.unlink()
    receipt = {
        "file": target.name,
        "duration": duration,
        "gain_db": gain,
        "sha256": digest,
    }
    note.write_text(json.dumps(receipt) + "\n", newline="\n")
    print(target.name, round(duration, 3), gain, flush=True)


def validate(data, media, durations):
    last = data["start"]
    files = {}
    seconds = {"sg": 0.0, "capcom": 0.0}
    for r in data["segments"]:
        if (not last <= r["start"] < r["end"] <= data["end"]
                or not isfinite(r["offset"]) or r["offset"] < 0):
            raise ValueError(r)
        last = r["end"]
        seconds[r["kind"]] += r["end"] - r["start"]
        files[r["file"]] = max(
            files.get(r["file"], 0), r["offset"] + r["end"] - r["start"]
        )
    for name, end in files.items():
        if name in durations:
            length = durations[name]
        elif media is None:
            raise ValueError(f"Missing duration for {name}")
        else:
            path = media.parent / name
            length = float(
                subprocess.check_output(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-show_entries",
                        "stream=duration",
                        "-of",
                        "csv=p=0",
                        str(path),
                    ]
                )
            )
        if not isfinite(length) or end > length + 0.002:
            raise ValueError(f"{name} ends at {length} before requested {end}")
    if set(durations) - set(files):
        raise ValueError(f"Unused audio {set(durations) - set(files)}")
    print(
        len(data["segments"]),
        "ranges",
        len(durations),
        "known durations",
        seconds,
        "uncovered",
        data["end"] - data["start"] - sum(seconds.values()),
    )


def export_index(public, encoded, check=False):
    target = public / "indexes/sgAudio.json"
    if not check:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".part")
        temp.write_bytes(encoded)
        temp.replace(target)
    if target.read_bytes() != encoded:
        raise ValueError(f"Soundtrack index differs from the catalog: {target}")
    print(f"Verified {target}")
