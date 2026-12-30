"""Exercise the shipped interpolator on both passes of the Station 7 panorama."""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from tv_scan import ROOT, WORK

sys.path.insert(0, str(Path(__file__).parent / "prototype"))
from check import FPS, START, STRIDE, compare

PAIRS = [
    (498, 613.5),
    (507, 607.5),
    (513.5, 605),
    (518.5, 599.5),
    (522, 599.5),
    (527, 596),
    (530, 595),
    (533.5, 590.5),
    (536, 588.5),
]


def verify():
    clips = json.loads((WORK / "clips.json").read_bytes())
    clip = next(r for r in clips if r["id"] == "eva2-genesis")
    index = json.loads(
        (ROOT.parent / "airt2/public/15/indexes/surfaceTv.json").read_bytes()
    )
    (shot,) = [r for s in index for r in s["shots"] if r["id"] == clip["id"]]
    video = cv2.VideoCapture(str(WORK.parent / "station.mp4"))

    def frame(second):
        k = round((second - START) * FPS / STRIDE)
        video.set(cv2.CAP_PROP_POS_FRAMES, k * STRIDE)
        ok, img = video.read()
        assert ok
        file_s = (np.ceil(START * 2 * FPS) / 2 + k * STRIDE) / FPS
        get = clip["start"] + file_s / clip["rate"]
        run = next(r for r in reversed(shot["runs"]) if r["start"] <= get)
        i = (get - run["start"]) * clip["rate"] * 4
        a, b = np.array(run["poses"][int(i) : int(i) + 2])[:, :4]
        d = b - a
        d[0] = (d[0] + 180) % 360 - 180
        pose = a + d * (i - int(i))
        return cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (5, 5), 1), pose

    offsets = []
    for a, b in PAIRS:
        left, x = frame(a)
        right, y = frame(b)
        errors = compare(left, right, x, y)
        offsets.extend(errors)
        print(a, b, errors)
    video.release()
    print(len(offsets), np.percentile(np.linalg.norm(offsets, axis=1), [50, 95]))


if __name__ == "__main__":
    verify()
