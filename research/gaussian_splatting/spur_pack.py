"""Encode the rover scene at half-millimetre resolution for an offline viewer."""
import base64
import json
from pathlib import Path

import numpy as np

from hadley_scene import OUT


def build():
    dest = OUT/"spur"
    with np.load(dest/"cloud.npz") as source:
        rows = source["observations"]
        rgb = source["rgb"]
    packed = np.zeros((len(rows),12),"u1")
    positions = np.rint(rows[:,:3]*2000)
    widths = np.rint(rows[:,6]*100000)
    if abs(positions).max()>32767 or widths.min()<1 or widths.max()>65535:
        raise ValueError("Check scene extents")
    packed[:,:6] = positions.astype("<i2").view("u1")
    packed[:,6:8] = widths[:,None].astype("<u2").view("u1")
    packed[:,8:11] = rgb
    packed[:,11] = rows[:,7]
    html = Path(__file__).with_name("spur.html").read_text(encoding="utf8")
    html = html.replace("PACKED_SPLATS",base64.b64encode(packed).decode())
    html = html.replace("CAMERA_CENTRES",json.dumps(json.loads((dest/"poses.json").read_bytes())["centers"]))
    (dest/"Spur.html").write_text(html,encoding="utf8",newline="\n")
    print("Points", len(rows), "bytes", len(html.encode()))


if __name__=="__main__":
    build()
