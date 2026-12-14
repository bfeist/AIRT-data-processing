"""Render separate, clean local review clips from inspected picture ranges."""

import hashlib
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from video_dvd import LOCAL, WORK
from video_review import soundtrack
from video_sources import CATALOG, read_table, write_table

OUT = LOCAL / "review" / "dvd"


def select(fits, ranges):
    for row in ranges:
        source = row["source"]
        for f in fits:
            if (source, row["stream"]) != (f["source"], f["stream"]):
                continue
            x, y = float(f["first_s"]), float(f["last_s"])
            a = max(x, float(row["in_s"]))
            b = min(y, float(row["out_s"]))
            if b - a < 12:
                continue
            start = float(f["get_first_s"])
            slope = (float(f["get_last_s"]) - start) / (y - x)
            lo, hi = start + (a - x) * slope, start + (b - x) * slope
            yield {
                "source": source,
                "stream": f["stream"],
                "in_s": a,
                "out_s": b,
                "get_start_s": round(lo, 6),
                "get_end_s": round(hi, 6),
                "file_per_get": f["file_per_get"],
                "fit_first_s": x,
                "fit_last_s": y,
                "subject": row["subject"],
                "status": "review",
            }


def render(r):
    a, b, lo, hi, rate = [
        float(r[k])
        for k in ("in_s", "out_s", "get_start_s", "get_end_s", "file_per_get")
    ]
    name = r["source"]
    key = hashlib.sha256(str(r).encode()).hexdigest()[:10]
    path = OUT / f"{lo:011.3f}-{name}-{key}.mp4"
    if not path.exists():
        samples = soundtrack(lo, hi)
        tmp = path.with_suffix(".part.mp4")
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-y",
            "-ss",
            str(a),
            "-threads",
            "3",
            "-t",
            str(b - a),
            "-i",
            str(WORK / (name + ".mkv")),
            "-f",
            "s16le",
            "-ar",
            "8000",
            "-ac",
            "1",
            "-i",
            "-",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-filter_threads",
            "3",
            "-vf",
            f"bwdif=mode=send_frame,setpts=(PTS-STARTPTS)/{rate},fps=30,scale=480:360,setsar=1",
            "-c:v",
            "h264_nvenc",
            "-preset",
            "p2",
            "-cq",
            "25",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            "32000",
            "-b:a",
            "64k",
            "-t",
            str(hi - lo),
            str(tmp),
        ]
        result = subprocess.run(
            cmd, input=samples.tobytes(), capture_output=True, check=False
        )
        if result.returncode:
            print(name, a, result.stderr.decode(errors="replace")[:180], flush=True)
            return None
        tmp.replace(path)
    return path


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    rows = sorted(
        select(
            read_table(WORK / "dvd_fits.tsv"), read_table(CATALOG / "dvd_ranges.tsv")
        ),
        key=lambda r: r["get_start_s"],
    )
    write_table(WORK / "dvd_review.tsv", rows)
    with ThreadPoolExecutor(3) as pool:
        paths = list(pool.map(render, rows))
    if not all(paths):
        sys.exit("Review failed, check source decoding")
    (OUT / "Apollo 15 DVD.m3u8").write_text(
        "#EXTM3U\n" + "".join(p.name + "\n" for p in paths),
        encoding="utf8",
        newline="\n",
    )
    print(len(rows), "reviews")
