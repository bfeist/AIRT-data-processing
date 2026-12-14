"""Cache navigated chapters and one-second picture samples for DVD review."""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from video_sources import CATALOG, ROOT, read_table

LOCAL = ROOT / ".local/video"
WORK = LOCAL / "chapters"


def chapters(d):
    for r in read_table(CATALOG / "dvd_titles.tsv"):
        if r["disc"] != f"APOLLO 15 D{d}.dvdmedia":
            continue
        t = int(r["title"])
        for c in range(1, int(r["chapters"]) + 1):
            for a in range(1, int(r["angles"]) + 1):
                if (d, t, c) == (1, 4, 1):
                    continue  # pilot and mosaic
                yield d, t, c, a


def cache(key):
    d, t, c, a = key
    name = f"D{d}T{t}C{c:02}A{a}"
    base = WORK / name
    movie = base.with_suffix(".mkv")
    if not movie.exists():
        tmp = base.with_suffix(".part.mkv")
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v",
            "error",
            "-f",
            "dvdvideo",
            "-title",
            str(t),
            "-angle",
            str(a),
            "-chapter_start",
            str(c),
            "-chapter_end",
            str(c),
            "-i",
            (LOCAL / "discs" / str(d)).as_posix(),
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-c",
            "copy",
            str(tmp),
        ]
        with base.with_suffix(".log").open("wb") as log:
            result = subprocess.run(cmd, stderr=log, check=False)
        if result.returncode:
            print(name, "navigation failed", flush=True)
            return
        tmp.replace(movie)
    if movie.stat().st_size < 1024:
        print(name, "empty", flush=True)
        return
    meta = base.with_suffix(".json")
    if not meta.exists():
        data = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,start_time,codec_name:format=duration",
                "-of",
                "json",
                str(movie),
            ]
        )
        meta.write_text(json.dumps(json.loads(data)), newline="\n")
    thumb = base.with_suffix(".gray")
    if not thumb.exists():
        tmp = base.with_suffix(".part.gray")
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-v",
                "error",
                "-threads",
                "3",
                "-i",
                str(movie),
                "-an",
                "-vf",
                "fps=1,scale=128:96:flags=area,format=gray",
                "-f",
                "rawvideo",
                str(tmp),
            ],
            check=True,
        )
        tmp.replace(thumb)
    print(name, thumb.stat().st_size // 12288, flush=True)


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(4) as pool:
        for disc in map(int, sys.argv[1:]):
            list(pool.map(cache, sorted(chapters(disc), key=lambda k: k[1] != 2)))
