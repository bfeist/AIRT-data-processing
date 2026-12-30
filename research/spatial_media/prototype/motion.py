"""Motion observations in the 640 x 480 Station 7 review encode."""
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from station7 import ROOT

CACHE = ROOT / ".local/spatial"
START = 465
FPS = 30000/1001
STRIDE = 5
COUNT = 8541


def motion(before, after):
    # Detect distributed background tracks. Suit, flare, blanking and dropout
    # masks are conservative. Recheck both ends so entering crew cannot steer.
    def prepare(frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 1.2)
        mask = cv2.dilate((frame.max(axis=2) > 177).astype("uint8"), np.ones((33, 33), np.uint8))
        mask[:22] = mask[-22:] = 1
        mask[:, :28] = mask[:, -36:] = 1
        return cv2.convertScaleAbs(gray, alpha=1.5), 1-mask

    prev, valid = prepare(before)
    next_gray, usable = prepare(after)
    points = cv2.goodFeaturesToTrack(prev, 240, .001, 12, mask=valid, blockSize=7)
    if points is None or len(points) < 4:
        return [0]*6
    params = dict(winSize=(25, 25), maxLevel=2)
    q, ok, err = cv2.calcOpticalFlowPyrLK(prev, next_gray, points, None, **params)
    r, reverse, _ = cv2.calcOpticalFlowPyrLK(next_gray, prev, q, None, **params)
    u, v = np.rint(q[:, 0]).astype(int).T
    good = (ok*reverse).ravel().astype(bool) & (err.ravel() < 12)
    good &= usable[v.clip(0, 479), u.clip(0, 639)] > 0
    good &= np.linalg.norm((r-points)[:, 0], axis=1) < 1.25
    a, b = points[good, 0]-[320, 240], q[good, 0]-[320, 240]
    if len(a) < 4:
        return [0]*6
    matrix, keep = cv2.estimateAffinePartial2D(a, b, ransacReprojThreshold=1.7)
    if matrix is None:
        return [0]*6
    kept = a[keep.ravel() > 0]
    width, height = np.ptp(kept, axis=0)
    scale = np.hypot(*matrix[:, 0])
    return [matrix[0, 2], matrix[1, 2], np.log(scale), np.degrees(np.arctan2(*matrix[::-1, 0])),
            len(kept), max(width, height)]


def extract():
    cap = cv2.VideoCapture(str(CACHE / "station.mp4"))
    rows, edges, bands = [], [], []
    cv2.setNumThreads(3)
    for i in range(COUNT):
        if i % STRIDE:
            cap.grab()
            continue
        ok, frame = cap.read()
        if not ok:
            raise ValueError(i)
        rows.append([0]*6 if not i else motion(previous, frame))
        previous = frame
        gray = cv2.medianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), 7)
        edge = (gray[:, 32:608:4] > 42).argmax(axis=0)
        blocked = cv2.dilate((frame.max(axis=2) > 185).astype("uint8"),
                             np.ones((21, 21), np.uint8))[0:345, 32:608:4].any(axis=0)
        edge[blocked | (edge < 12) | (edge > 360)] = -1
        edges.append(edge)
        # Broadcast errors have saturated rows or strong chroma over the sky.
        rgb = frame[4:-4:2, 30:-30:4].astype(float)
        bands.append(np.ptp(rgb, axis=2).mean(axis=1).max())
    cap.release()
    np.savez(CACHE / "flow.npz", flow=rows, edges=edges, bands=bands)


if __name__ == "__main__":
    extract()
