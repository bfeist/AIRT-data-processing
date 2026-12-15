"""Check decoded SG speech timing against cached CAPCOM reference vectors.

Sample the strongest two-second spectral match in each ten-second bin. Search
the decoded MP3 and first-pass PCM separately within 1.75 s of the expected
position. This tests whether rendering preserved the fitted displacement. It
uses the scan's original evidence and cannot independently validate mission GET.
"""

import argparse
import csv
import json
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np
from sg_media import MEDIA
from sg_replay import CACHE, HERE, features

base = CACHE.parent
root = base / "sg/pause-scan"
cat = HERE / "MISSION_DATA/15/catalog"
plan = json.loads((cat / "sg_refit/map.json").read_bytes())
segs = json.loads((cat / "sg_web/manifest.json").read_bytes())["segments"]


@lru_cache(maxsize=24)
def chunk(ch, i):
    return np.load(root / str(ch) / f"{i}.npy").astype("f").T


def correlate(audio, oldpos, newpos, ref, ch):
    j = round(ref * 40)
    k = j // 36000
    y = chunk(ch, k)
    j -= k * 36000
    if j < 45 or j + 45 > y.shape[1]:
        return
    y = y[:, j - 40 : j + 40].astype("f")
    i = round(newpos * 8000)
    if i < 22000 or i + 22000 >= len(audio):
        return
    x = features(audio[i - 22000 : i + 22000].astype("f") / 32768)
    windows = np.lib.stride_tricks.sliding_window_view(x, 80, axis=1)
    score = np.einsum("ijk,ik->j", windows, y) / np.maximum(
        np.sqrt(np.einsum("ijk,ijk->j", windows, windows)) * np.linalg.norm(y), 1e-6
    )
    m = int(np.argmax(score))
    return round(newpos - oldpos + (m - 70) / 40, 4), round(float(score[m]), 3)


def validate(name, media, folder):
    flight = plan["reels"][name]["kind"] == "flight_mix"
    orig = ("255-PAOa-" if flight else "") + name
    pcm = np.memmap(base / "sg" / (orig + ".s16"), dtype="<i2", mode="r")
    path = media / ("A15_SG_" + name + ".mp3")
    audio = np.frombuffer(
        subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-xerror",
                "-i",
                str(path),
                "-f",
                "s16le",
                "pipe:1",
            ]
        ),
        dtype="<i2",
    )
    x, y = np.array(plan["reels"][name]["knots"]).T
    clips = [
        s for s in segs if s["file"].endswith(name + ".mp3") and s["timing"] != "replay"
    ]
    with (root / (orig + ".tsv")).open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    candidates = {}
    for r in rows:
        u = float(r["file_s"])
        if float(r["score"]) < 0.65:
            continue
        shift = float(np.interp(u, x, y, left=0, right=0))
        s = next(
            (
                s
                for s in clips
                if s["offset"] <= u < s["offset"] + s["end"] - s["start"]
            ),
            None,
        )
        if not s:
            continue
        g = s["start"] + u - s["offset"]
        ref = float(r["matched_get"])
        if any(
            a < u + 1 and u - 1 < b for a, b in plan["exclude_file_s"].get(name, ())
        ):
            continue
        if any(
            a < ref + 1 and ref - 1 < b
            for a, b in plan["exclude_capcom_get"].get(r["channel"], ())
        ):
            continue
        if abs(ref - g) > 12:
            continue
        index = int(u // 10)
        if index not in candidates or float(r["score"]) > candidates[index][0]:
            candidates[index] = float(r["score"]), u, shift, g, ref, int(r["channel"])
    out = []
    for _, u, d, g, ref, ch in sorted(candidates.values(), key=lambda p: p[1]):
        old = correlate(pcm, u, u, ref, ch)
        new = correlate(audio, u, u + d, ref, ch)
        if not old or not new:
            continue
        out.append(
            [
                name,
                round(u, 3),
                round(g, 4),
                ref,
                ch,
                round(d, 4),
                round(g + old[0] - ref, 4),
                round(g + new[0] - ref, 4),
                old[1],
                new[1],
                round(new[0] - old[0] - d, 4),
            ]
        )
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / (name + ".tsv")).open("w", newline="") as stream:
        w = csv.writer(stream, delimiter="\t", lineterminator="\n")
        w.writerow(
            [
                "reel",
                "file_s",
                "old_get",
                "reference",
                "channel",
                "planned",
                "old_error",
                "new_error",
                "old_peak",
                "new_peak",
                "render_error",
            ]
        )
        w.writerows(out)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--media", type=Path, default=MEDIA)
    p.add_argument("--output", type=Path, default=base / "sg-refit/checks")
    args = p.parse_args()
    rows = []
    for name in plan["reels"]:
        found = validate(name, args.media, args.output)
        rows.extend(found)
        print(name, len(found), "windows")
    sample = np.array(
        [r[5:] for r in rows if r[8] >= 0.55 and r[9] >= 0.55 and abs(r[5]) > 0.1]
    )
    if not len(sample):
        raise ValueError("No validated shifts")
    print(len(sample), "verified shifted windows")
    print(
        "Mean absolute CAPCOM difference before and after (seconds)",
        np.mean(abs(sample[:, 1:3]), axis=0),
    )
    print("Timing residual over 100 ms", sum(abs(sample[:, 5]) > 0.1))
    if np.quantile(abs(sample[:, 5]), 0.99) > 0.1:
        raise ValueError("Check the applied speed maps against the scan")


if __name__ == "__main__":
    main()
