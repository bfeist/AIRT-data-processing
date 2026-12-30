"""Review held DVD chapters independently of the approved surface edition."""

import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
from tv_scan import OUT, WORK

DISCS = Path(
    "V:/Documentaries - Movies/! Spaceflight/Spacecraft Films - Apollo 15 - Man Must Explore"
)
CHAPTERS = [
    (3, 2, 2),
    (6, 2, 2),
    (6, 2, 3),
    (6, 2, 1),
    (6, 2, 7),
    (6, 2, 8),
    (6, 2, 9),
    (5, 2, 38),
    (5, 2, 39),
    (5, 2, 40),
    (5, 3, 1),
]


def review(d, t, c):
    name = f"D{d}T{t}C{c:02}A1"
    target = WORK / (name + ".gray")
    if not target.exists():
        result = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-f",
                "dvdvideo",
                "-title",
                str(t),
                "-angle",
                "1",
                "-chapter_start",
                str(c),
                "-chapter_end",
                str(c),
                "-i",
                (DISCS / f"APOLLO 15 D{d}.dvdmedia").as_posix(),
                "-map",
                "0:v:0",
                "-an",
                "-vf",
                "fps=1,scale=160:120:flags=area",
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                "pipe:1",
            ],
            stdout=subprocess.PIPE,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        target.write_bytes(result.stdout)
    samples = np.fromfile(target, dtype=np.uint8).reshape(-1, 120, 160)
    print(name, len(samples), flush=True)
    # Retain a trace of picture changes for each cut, independent of audio.
    return {
        "chapter": name,
        "samples": len(samples),
        "sha256": hashlib.sha256(samples).hexdigest(),
        "delta": np.abs(np.diff(samples.astype("i2"), axis=0))
        .mean(axis=(1, 2))
        .round(3)
        .tolist(),
    }


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    rows = [review(*key) for key in CHAPTERS]
    (OUT / "tv_held.json").write_bytes(
        (json.dumps(rows, separators=(",", ":")) + "\n").encode()
    )
