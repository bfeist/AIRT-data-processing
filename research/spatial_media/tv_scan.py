"""Measure the approved A15 TV edition at four samples per file second."""

import csv
import hashlib
import json
import shutil
from concurrent.futures import ThreadPoolExecutor

import av
import cv2
import numpy as np
from station7 import CAT, MEDIA, ROOT

WORK = ROOT / ".local/spatial/tv_scan"
VIDEO = MEDIA / "video"
OUT = CAT / "spatial_media"


def clips():
    rows = json.loads((VIDEO / "videoClips.json").read_bytes())["clips"]
    with (CAT / "video/web.tsv").open(encoding="utf8") as f:
        catalog = {r["id"]: r for r in csv.DictReader(f, delimiter="\t")}
    for row in rows:
        if not 400000 < row["start"] < 623000 or row["id"].startswith("bbc-"):
            continue
        item = catalog[row["id"]]
        assert item["status"] == "approved" and item["simulation"] == "0"
        assert abs(float(item["get_start_s"]) - row["start"]) < 0.001
        yield dict(row, sha256=item["sha256"])


def track(prev, now):
    mask = cv2.dilate((prev > 185).astype("uint8"), np.ones((13, 13), np.uint8))
    mask[:14] = mask[-14:] = mask[:, :18] = mask[:, -22:] = 1
    p = cv2.goodFeaturesToTrack(prev, 110, 0.002, 8, mask=1 - mask, blockSize=5)
    if p is None or len(p) < 6:
        return [0] * 6
    q, ok, err = cv2.calcOpticalFlowPyrLK(
        prev, now, p, None, winSize=(17, 17), maxLevel=3
    )
    use = (ok[:, 0] > 0) & (err[:, 0] < 13)
    a, b = p[use, 0] * 2 - [319, 239], q[use, 0] * 2 - [319, 239]
    if len(a) < 6:
        return [0] * 6
    m, keep = cv2.estimateAffinePartial2D(a, b, ransacReprojThreshold=2.8)
    if m is None or keep.sum() < 4:
        return [0] * 6
    return [
        *m[:, 2],
        np.log(max(0.01, np.hypot(*m[:, 0]))),
        np.degrees(np.arctan2(*m[::-1, 0])),
        keep.sum(),
        np.ptp(a[keep[:, 0] > 0], axis=0).max(),
    ]


def source(clip):
    path = WORK / clip["file"]
    if not path.exists():
        for d in [WORK.parent, WORK.parent / "tv", VIDEO]:
            if (d / path.name).exists():
                shutil.copyfile(d / path.name, path)
                break
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != clip["sha256"]:
            raise ValueError(path)
    return path


def scan(clip):
    name = clip["id"]
    output = WORK / (name + ".npz")
    if output.exists():
        return
    path = source(clip)
    times, motion, edges, frames = [], [], [], []
    last = None
    with av.open(str(path)) as video:
        stream = video.streams.video[0]
        stream.thread_count = 2
        stream.thread_type = "FRAME"
        for frame in video.decode(stream):
            if frame.time < clip["offset"] + len(times) * 0.25:
                continue
            if frame.time >= clip["offset"] + clip["duration"] * clip["rate"]:
                break
            assert (frame.width, frame.height, frame.format.name) == (
                720,
                480,
                "yuv420p",
            )
            times.append(frame.time)
            y = frame.planes[0]
            gray = np.frombuffer(y, np.uint8).reshape(-1, y.line_size)[:480, :720]
            small = cv2.resize(gray, (320, 240), interpolation=cv2.INTER_AREA)
            smooth = cv2.GaussianBlur(small, (5, 5), 1)
            motion.append(track(last, smooth) if last is not None else [0] * 6)
            last = smooth
            frames.append(cv2.resize(small, (160, 120), interpolation=cv2.INTER_AREA))
            v = cv2.medianBlur(small, 5)[8:204, 16:304:2]
            edge = (v[None] > np.array([43, 53, 68], np.uint8)[:, None, None]).argmax(
                axis=1
            )
            edges.append(np.where(edge < 3, -1, edge * 2 + 16))
    assert (
        len(times)
        and abs(times[-1] - clip["offset"] - clip["duration"] * clip["rate"]) < 0.5
    )
    np.savez(
        output,
        times=times,
        flow=np.array(motion, "f4"),
        edges=np.array(edges, "i2"),
        frames=frames,
        sha256=clip["sha256"],
    )
    print(name, len(times), flush=True)


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    cv2.setNumThreads(1)
    rows = list(clips())
    (WORK / "clips.json").write_bytes(json.dumps(rows, indent=2).encode())
    with ThreadPoolExecutor(7) as pool:
        jobs = [
            pool.submit(scan, row) for row in sorted(rows, key=lambda r: -r["duration"])
        ]
        for job in jobs:
            job.result()
