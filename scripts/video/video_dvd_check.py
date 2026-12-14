"""Audit the local DVD playlist against the measured edit and picture cache."""

import hashlib
import json
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from video_dvd import WORK, chapters
from video_dvd_review import OUT
from video_sources import read_table, write_table


def inventory(rows):
    counts = Counter(r["source"] for r in rows)
    seen = {}
    for disc in range(1, 7):
        for d, t, c, a in chapters(disc):
            name = f"D{d}T{t}C{c:02}A{a}"
            base = WORK / name
            path = base.with_suffix(".gray")
            duration = digest = duplicate = ""
            if path.exists():
                duration = json.loads(base.with_suffix(".json").read_bytes())["format"][
                    "duration"
                ]
                with path.open("rb") as f:
                    digest = hashlib.file_digest(f, "sha256").hexdigest()
                duplicate = seen.get(digest, "")
                seen.setdefault(digest, name)
                state = "review" if counts[name] else "unselected"
            else:
                state = (
                    "empty"
                    if base.with_suffix(".mkv").exists()
                    else "navigation-failed"
                )
            yield {
                "source": name,
                "state": state,
                "duration_s": duration,
                "reviews": counts[name],
                "identical_samples": duplicate,
                "gray_1fps_sha256": digest,
            }


def check(pair):
    r, path = pair
    n = r["source"]
    if (
        "-" + n + "-" not in path.name
        or abs(float(path.name.split("-")[0]) - float(r["get_start_s"])) > 0.001
    ):
        raise ValueError(path)
    data = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,duration,width,height,start_time",
                "-of",
                "json",
                str(path),
            ]
        )
    )
    v, a = data["streams"]
    expected = float(r["get_end_s"]) - float(r["get_start_s"])
    if (v["width"], v["height"], a["codec_type"]) != (480, 360, "audio") or any(
        abs(float(s["duration"]) - expected) > 0.08
        or abs(float(s["start_time"])) > 0.04
        for s in (v, a)
    ):
        raise ValueError((path, data, expected))
    # Check the mission insignia region against a known audio-only slate.
    x = np.memmap(WORK / (n + ".gray"), "B", "r").reshape(-1, 96, 128)
    sample = x[int(float(r["in_s"])) : int(float(r["out_s"])) + 1, 26:46, 53:75]
    slate = np.memmap(WORK / "D4T2C01A1.gray", "B", "r").reshape(-1, 96, 128)[
        100, 26:46, 53:75
    ]
    if np.abs(sample.astype(float) - slate).mean((1, 2)).min() < 15:
        raise ValueError(f"Possible card in {path}")
    return expected


if __name__ == "__main__":
    rows = read_table(WORK / "dvd_review.tsv")
    paths = [
        OUT / p
        for p in (OUT / "Apollo 15 DVD.m3u8")
        .read_text(encoding="utf8")
        .splitlines()[1:]
    ]
    with ThreadPoolExecutor(6) as pool:
        seconds = sum(pool.map(check, zip(rows, paths, strict=True)))
    write_table(WORK / "dvd_chapters.tsv", list(inventory(rows)))
    print(len(paths), "verified", round(seconds, 3), "clip seconds")
