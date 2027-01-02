"""Check TV-to-film direction overlap and reciprocal detail at a common scale."""
import json
import cv2
import numpy as np

from hadley_scene import camera
from station_pan import DEST, TOP, PPD
from station7 import angles


def compare(row, film, owner, detect):
    p = row["pose"]
    y, x = np.mgrid[0:480:2, 0:640:2].astype("f")
    az, el = angles(p, x-319.5, 239.5-y)
    grid = np.dstack([(az%360)*PPD-.5, (TOP-el)*PPD-.5]).astype("f")
    a = cv2.remap(film, grid, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
    src = cv2.remap(owner, grid, None, cv2.INTER_NEAREST, borderMode=cv2.BORDER_WRAP)
    src[(el >= TOP) | (el <= -45)] = 0
    b = cv2.imread(str(DEST/"tv"/f"{row['id']}.jpg"), 0)[::2, ::2].copy()
    b = cv2.medianBlur(b, 3)
    valid = (src > 0) & (a > 38) & (b > 28) & (b < 238) & (el < 1.)
    valid = cv2.erode(valid.astype("u1"), np.ones((13, 13), "u1"))
    valid[:20] = valid[-20:] = valid[:, :20] = valid[:, -20:] = 0
    record = dict(dominant=int(np.bincount(src.flatten(), minlength=23)[1:].argmax()+12201)
                  if src.any() else None, fraction=float(np.round((src > 0).mean(), 4)))
    if not detect:
        return record, []
    def high(img):
        return img.astype("f")-cv2.GaussianBlur(img.astype("f"), (0, 0), 4)
    corners = cv2.goodFeaturesToTrack(a, 60, .008, 12, mask=valid, blockSize=5)
    a, b = high(a), high(b)
    matches = []
    for x, y in ([] if corners is None else corners[:, 0].astype(int)):
        def best(i, j, u, v):
            patch = i[v-7:v+8, u-7:u+8]
            if patch.std() < 2:
                return None
            window = j[v-19:v+20, u-19:u+20]
            scores = cv2.matchTemplate(window, patch, cv2.TM_CCOEFF_NORMED)
            _, peak, _, (cx, cy) = cv2.minMaxLoc(scores)
            scores[max(0, cy-3):cy+4, max(0, cx-3):cx+4] = -1
            if peak > .65 and peak-scores.max() > .09:
                return u+cx-12, v+cy-12, round(peak, 4)
        peak = best(a, b, x, y)
        if peak is None or not valid[peak[1], peak[0]]:
            continue
        check = best(b, a, *peak[:2])
        if check and np.hypot(check[0]-x, check[1]-y) <= 1:
            matches.append([int(src[y, x])+12200, int(x*2), int(y*2), int(peak[0]*2),
                            int(peak[1]*2), peak[2]])
    return record, matches


def run():
    frames = json.loads((DEST/"frames.json").read_bytes())
    film = cv2.imread(str(DEST/"pan.jpg"), 0)
    owner = cv2.imread(str(DEST/"owner.png"), 0)
    # Count directional coverage, including sky. Do not interpret it as added ground.
    grid = owner[::15, ::15] > 0
    el, az = np.deg2rad(np.mgrid[30:-45:-.5, 0:360:.5])
    rays = np.stack([np.sin(az)*np.cos(el), np.cos(az)*np.cos(el), np.sin(el)], -1)
    covered = np.zeros_like(grid)
    sky = np.zeros_like(grid)
    observations = {}
    for row in frames:
        p = row["pose"]
        x, y, z = np.moveaxis(rays @ camera(p).T, 2, 0)
        ok = (abs(x)*p[3] < 319*z) & (abs(y)*p[3] < 239*z)
        covered |= ok
        if row["flags"] == [1, 1]:
            sky |= ok
        record, matches = compare(row, film, owner, True)
        row.update(record)
        if matches:
            observations[row["id"]] = matches
    report = dict(photo=int(grid.sum()), tv=int(covered.sum()), both=int((covered & grid).sum()),
                  tv_only=int((covered & ~grid).sum()), anchored_only=int((sky & ~grid).sum()),
                  pairs=observations)
    (DEST/"overlap.json").write_text(json.dumps(report, separators=(",", ":"))+"\n", newline="\n")
    (DEST/"timed.json").write_text(json.dumps(frames, separators=(",", ":"))+"\n", newline="\n")
    print({k:v for k,v in report.items() if k != "pairs"}, sum(map(len, observations.values())),
          len(observations), sorted([(len(v), k) for k,v in observations.items()])[-10:])


if __name__ == "__main__":
    run()
