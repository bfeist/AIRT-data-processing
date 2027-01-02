"""Render a full azimuth band from the 22 measured Station 7 film directions."""
import json

import cv2
import numpy as np

from hadley_scene import EVIDENCE, OUT, camera, h

DEST = OUT/"station-wide"
BASE = OUT/"station7"
PPD = 30
N = 360*PPD
TOP = 30
BOTTOM = -45


def directions():
    poses = h.read(EVIDENCE/"directions.json")["directions"]
    return {k: poses[f"AS15-90-{k}"]["pose"] for k in range(12201, 12223)}


def render():
    dest = np.zeros(((TOP-BOTTOM)*PPD, N, 3), "f")
    best = np.zeros(dest.shape[:2], "f")
    total = np.zeros_like(best)
    owner = np.zeros_like(best, "u1")
    poses = directions()
    el = np.deg2rad(TOP-(np.arange(len(best), dtype="f")[:, None]+.5)/PPD)
    for k, pose in poses.items():
        cols = np.arange(-33*PPD, 33*PPD)+int(pose[0]*PPD)
        az = np.deg2rad((cols.astype("f")+.5)/PPD)
        x, y, z = [e*np.sin(az)*np.cos(el)+n*np.cos(az)*np.cos(el)+u*np.sin(el)
                   for e, n, u in camera(pose).astype("f")]
        f = 1440*.1804*pose[3]/10
        x, y = x/z*f+720, y/z*f+720
        src = cv2.imread(str(BASE/"images"/f"AS15-90-{k}.jpg"))
        view = cv2.remap(src, x, y, cv2.INTER_LINEAR)
        edge = 689-np.maximum(abs(x-720), abs(y-720))
        # Favour the optical axis. Short transitions avoid smearing the foreground.
        strength = np.minimum(np.clip(edge/60, 0, 1), 1.)**2
        strength *= np.exp(-((x-720)**2+.3*(y-720)**2)/205**2)
        idx = cols%N
        owner[:, idx] = np.where(strength > best[:, idx], k-12200, owner[:, idx])
        best[:, idx] = np.maximum(best[:, idx], strength)
        dest[:, idx] += view*strength[..., None]
        total[:, idx] += strength
    rgb = (dest/np.maximum(total[..., None], 1e-12)).round().clip(0, 255).astype("u1")
    rgb[owner == 0] = (39, 28, 19)
    cv2.imwrite(str(DEST/"pan.jpg"), rgb, [cv2.IMWRITE_JPEG_QUALITY, 96])
    cv2.imwrite(str(DEST/"owner.png"), owner)
    cv2.imwrite(str(DEST/"overview.jpg"), cv2.resize(rgb, (2160, 450), interpolation=3))
    print(np.bincount(owner.flatten()), int((owner > 0).any(0).sum()))
    (DEST/"directions.json").write_text(json.dumps(poses, indent=2)+"\n", newline="\n")


if __name__ == "__main__":
    render()
