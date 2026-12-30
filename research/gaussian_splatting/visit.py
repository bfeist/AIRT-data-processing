"""Pack the Genesis stereo patch into a self-contained, offline Gaussian viewer."""

import argparse
import base64
import json
from pathlib import Path

import av
import cv2
import numpy as np

from genesis import F
from hadley_scene import MEDIA, OUT, composite, digest, ply


def samples(folder):
    with np.load(folder / "stereo.npz") as src:
        flag = src["flags"][::2, ::2]
        valid = flag > 0
        y, x = np.nonzero(valid)
        xyz = src["xyz"][::2, ::2][valid] * src["scale"]
        rgb = src["rgb"][::2, ::2][valid][:, ::-1].copy()
        return xyz, rgb, flag[valid], np.column_stack([x, y])*2, src["scale"].item()


def pack(xyz, rgb, flags):
    coords = np.rint(xyz*10000)
    if np.max(abs(coords[:, :2])) > 32767 or coords[:, 2].min() < 1 or coords[:, 2].max() > 65535:
        raise ValueError("Outside viewer range")
    encoded = np.zeros((len(xyz), 10), dtype="u1")
    encoded[:, :4] = coords[:, :2].astype("<i2").view("u1")
    encoded[:, 4:6] = coords[:, 2:].astype("<u2").view("u1")
    encoded[:, 6:9] = rgb
    encoded[:, 9] = flags
    return base64.b64encode(encoded.tobytes()).decode()


def view(xyz, rgb, center, target, size):
    width, height = size
    f = min(height*1.43, width*1.09)
    forward = np.subtract(target, center)
    forward /= np.linalg.norm(forward)
    right = np.cross([0, 1, 0], forward)
    right /= np.linalg.norm(right)
    axes = np.stack([right, np.cross(forward, right), forward])
    x, y, z = ((xyz - center) @ axes.T).T
    uv = np.column_stack([x/z, y/z])*f + [width/2, height/2]
    var = .16 + (1.65*xyz[:, 2]*f/(F*z))**2
    cov = np.column_stack([var, np.zeros(len(z)), var])
    image = composite(width, height, np.argsort(z), uv, cov, rgb)
    return (image[:, :, :3] + (1-image[:, :, 3:])*[16, 31, 43]).clip(0, 255).astype("u1")


def preview(folder, xyz, rgb, scale):
    size = (896, 608)
    target = [.12, -.125, 2.22]
    first = view(xyz, rgb, [scale/2, 0, 0], target, size)
    cv2.imwrite(str(folder/"preview.jpg"), first[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 95])
    with av.open(str(folder/"move.mp4"), "w") as output:
        stream = output.add_stream("libx264", rate=24)
        stream.width, stream.height = size
        stream.pix_fmt = "yuv420p"
        stream.options = {"crf": "17", "preset": "fast"}
        for t in np.linspace(0, 2*np.pi, 144, endpoint=False):
            center = [scale/2 + .37*np.sin(t), -.085*(1-np.cos(t)), .24*(1-np.cos(t))]
            image = view(xyz, rgb, center, target, size)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            for packet in stream.encode(frame):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)


def build(folder, movie):
    xyz, rgb, flags, xy, scale = samples(folder)
    stats = json.loads((folder / "genesis.json").read_bytes())
    photos = []
    for info in sorted(stats["inputs"] + [check["camera"] for check in stats["checks"]], key=lambda r: r["id"]):
        number = info["id"][-5:]
        path = OUT / "genesis" / (number + ".jpg")
        if not path.exists():
            path = MEDIA / "images/flight/4175" / (info["id"] + ".jpg")
        digest(path, info["sha256"])
        image = cv2.resize(cv2.imread(str(path)), (960, 960), interpolation=cv2.INTER_AREA)
        ok, jpg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if not ok:
            raise ValueError("Source thumbnail")
        photos.append(dict(number=number, get=info["get_estimate"], image=base64.b64encode(jpg).decode()))
    html = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    html = html.replace("BASELINE", str(scale)).replace("PHOTO_LIST", json.dumps(photos))
    html = html.replace("FOCAL_PX", str(F))
    html = html.replace("CLOUD_DATA", pack(xyz, rgb, flags))
    (folder / "Genesis.html").write_text(html, encoding="utf8", newline="\n")
    print("Viewer splats", len(xyz), np.bincount(flags))
    axes = np.broadcast_to(np.eye(3), (len(xyz), 3, 3))
    sigma = 1.65*xyz[:, 2:]/F
    ply(folder / "Genesis.ply", xyz, axes, np.repeat(sigma, 3, axis=1), rgb)
    np.savez_compressed(folder / "Genesis.npz", rectified_xy=xy.astype("<u2"), evidence=flags)
    if movie:
        preview(folder, xyz, rgb, scale)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT/"genesis")
    parser.add_argument("--movie", action="store_true")
    args = parser.parse_args()
    build(args.out, args.movie)
