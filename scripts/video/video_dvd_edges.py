"""Compare each review's endpoints with nearby fields from its DVD chapter."""

import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from video_dvd import WORK
from video_dvd_review import OUT
from video_sources import read_table, write_table


def frames(path, start, duration, fields):
    filters = "scale=80:60:flags=area,format=gray"
    if fields:
        filters = "separatefields," + filters
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error", "-threads", "2",
        "-ss", str(start), "-i", str(path), "-t", str(duration),
        "-an", "-filter_threads", "1", "-vf", filters,
        "-fps_mode", "passthrough", "-enc_time_base", "1:60000",
        "-f", "rawvideo", "-",
    ]
    return np.frombuffer(subprocess.check_output(cmd), np.uint8).reshape(-1, 60, 80)


def measure(pair):
    row, name = pair
    source = row["source"]
    path = OUT / name
    if f"-{source}-" not in name:
        raise ValueError(name)
    duration = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "stream=duration",
        "-select_streams", "v", "-of", "csv=p=0", str(path),
    ]))
    expected = float(row["get_end_s"]) - float(row["get_start_s"])
    result = dict(row, filename=name, duration_error_s=round(duration - expected, 5))
    for side, start, index in (("in", 0, 0), ("out", duration - 0.24, -1)):
        t = float(row[side + "_s"])
        x = frames(WORK / (source + ".mkv"), t - 0.25, 0.5, True).astype(float)
        y = frames(path, start, 0.4, False)[index]
        result[side + "_fields"] = len(x)
        result[side + "_min_mae"] = round(np.abs(x - y).mean((1, 2)).min(), 2)
        step = np.abs(np.diff(x, axis=0)).mean((1, 2))
        result[side + "_max_step"] = round(step.max(), 2)
    return result


if __name__ == "__main__":
    rows = read_table(WORK / "dvd_review.tsv")
    names = (OUT / "Apollo 15 DVD.m3u8").read_text(encoding="utf8").splitlines()[1:]
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(measure, zip(rows, names, strict=True)))
    write_table(WORK / "dvd_edges.tsv", results)
