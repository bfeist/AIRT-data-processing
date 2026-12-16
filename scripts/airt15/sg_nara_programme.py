"""Selected Apollo 15 programme tracks on the original NARA IRIG clock."""

import hashlib
import json
import subprocess

from sg_media import CATALOG, encode, filename, sha
from sg_replay import CACHE


FILTER = "highpass=f=150,bandreject=f=1000:t=h:w=40"


def sources():
    return json.loads((CATALOG / "nara_programme.json").read_bytes())


def identity(item):
    return hashlib.sha256((item["wav_sha256"] + FILTER).encode()).hexdigest()


def render(root, media):
    for tape, item in sources().items():
        folder = root / ("255-PAOa-" + tape)
        metadata = folder / (tape + ".json")
        wav = folder / item["wav"]
        if sha(metadata) != item["metadata_sha256"] or sha(wav) != item["wav_sha256"]:
            raise ValueError(f"Changed NARA render for {tape}")
        record = json.loads(metadata.read_bytes())
        for a, b in item["spans"]:
            if not any(
                s["output_start_s"] <= a < b <= s["output_end_s"]
                and s["get_equals_output_plus_s"] == item["get_zero_s"]
                for s in record["segments"]
            ):
                raise ValueError(f"Check IRIG boundaries for {tape} at {a} to {b}")
        cache = CACHE / "nara" / identity(item)
        cache.mkdir(parents=True, exist_ok=True)
        pcm = cache / (tape + ".s16")
        if not pcm.exists():
            part = pcm.with_suffix(".part")
            subprocess.run([
                "ffmpeg", "-v", "error", "-xerror", "-y", "-i", str(wav),
                "-af", FILTER, "-ar", "8000", "-ac", "1", "-f", "s16le", str(part),
            ], check=True)
            part.replace(pcm)
        if abs(pcm.stat().st_size / 16000 - record["output_duration_s"]) > .002:
            raise ValueError(f"Wrong duration for {tape}")
        encode(pcm, media)
        yield {**json.loads(pcm.with_suffix(".receipt").read_bytes()),
               "nara_sha256": identity(item)}


def check(records):
    expected = {filename(t): identity(item) for t, item in sources().items()}
    actual = {r["file"]: r["nara_sha256"] for r in records if "nara_sha256" in r}
    if expected != actual:
        raise ValueError("NARA programme tracks need rebuilding")


def clips():
    from sg_timeline import Clip

    for tape, item in sources().items():
        zero = item["get_zero_s"]
        for a, b in item["spans"]:
            yield Clip(zero + a, zero + b, a, "SG_audio/" + filename(tape),
                       priority=2, timing="irig")
