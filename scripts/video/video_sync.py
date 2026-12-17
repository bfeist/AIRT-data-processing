"""Measure independent DVD-to-GET anchors against the existing SG edit."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from video_sources import (
    CATALOG,
    DVD_ROOT,
    MASTERS,
    ROOT,
    media_path,
    sources,
    write_table,
)

sys.path.insert(0, str(ROOT / "scripts"))
from airt.matching import features, match

CACHE = ROOT / ".local/airt15/sg"

SG = CATALOG.parent / "sg_web/manifest.json"
HZ = 8000


def reference(start, end, cache=CACHE, manifest=SG):
    """Reassemble only scheduled SG, including file changes, skips and replays."""
    pcm = np.zeros(round((end - start) * HZ), dtype=np.float32)
    spans = []
    for seg in json.loads(manifest.read_bytes())["segments"]:
        a, b = max(start, seg["start"]), min(end, seg["end"])
        if a >= b or seg["kind"] != "sg":
            continue
        name = Path(seg["file"]).stem.removeprefix("A15_SG_")
        path = cache / (name + ".s16")
        if not path.exists():
            path = cache / ("255-PAOa-" + name + ".s16")
        i, j = round((a - start) * HZ), round((b - start) * HZ)
        offset = round((seg["offset"] + a - seg["start"]) * HZ)
        samples = np.memmap(path, mode="r", dtype="<i2")[offset : offset + j - i]
        # Manifest endpoints and cache lengths round independently. Exclude
        # missing edge samples from the searchable span (544 and 553).
        if 0 < j - i - len(samples) <= 2:
            j = i + len(samples)
            b = min(b, start + j / HZ)
        pcm[i:j] = samples
        spans.append((a, b, seg["file"]))
    if not spans:
        raise ValueError("No SG coverage in this search window")
    return features(pcm / 32768), spans


def soundtrack(path, stream):
    return subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-nostdin",
            "-i",
            str(path),
            "-map",
            f"0:a:{stream}",
            "-ac",
            "1",
            "-ar",
            str(HZ),
            "-f",
            "s16le",
            "-",
        ]
    )


def anchors(data, origin, ref, spans, start, step):
    # sg_replay matches 8-second windows on a 25 ms grid. Use window centres.
    query = features(np.frombuffer(data, dtype="<i2").astype("f") / 32768)
    for i, j, score in match(query, ref, step):
        get = start + j + 4
        for a, b, file in spans:
            if a <= get - 4 and get + 4 <= b:
                yield {
                    "file_s": round(origin + i + 4, 6),
                    "get_s": round(float(get), 6),
                    "correlation": round(float(score), 4),
                    "reference": file,
                }
                break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="+")
    parser.add_argument(
        "--get", nargs=2, type=float, required=True, metavar=("FROM", "TO")
    )
    parser.add_argument("--stream", type=int, default=0)
    parser.add_argument("--step", type=int, default=4)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--dvd", type=Path, default=DVD_ROOT)
    parser.add_argument("--masters", type=Path, default=MASTERS)
    args = parser.parse_args()
    start, end = args.get
    if not 9 <= end - start <= 7200 or args.step < 1 or args.stream < 0:
        parser.error(
            "Use a 9–7200 second reference, positive step and non-negative stream"
        )
    rows = sources()
    ref, spans = reference(start, end, args.cache)
    results = []
    for sid in args.ids:
        row = rows[sid]
        if not row["audio"] or args.stream >= len(row["audio"].split("|")):
            parser.error(f"No audio stream {args.stream} on {sid}")
        origin = float(row["audio_start_s"].split("|")[args.stream])
        data = soundtrack(media_path(row, args.dvd, args.masters), args.stream)
        checksum = hashlib.sha256(data).hexdigest()
        hits = list(anchors(data, origin, ref, spans, start, args.step))
        print(sid, checksum[:12], len(hits), "matches", flush=True)
        results.extend(
            dict(source=sid, stream=args.stream, **hit, pcm_sha256=checksum)
            for hit in hits
        )
    write_table(args.out, results)


if __name__ == "__main__":
    main()
