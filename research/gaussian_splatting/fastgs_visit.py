"""Publish a movable comparison, degree-zero PLY and a silent FastGS camera pass."""
import argparse
import base64
import json
from pathlib import Path

import av
import cv2
import numpy as np

from fastgs_api import rasterize
from fit_genesis import gpu, initialize
from genesis import F
from hadley_scene import MEDIA, OUT, ROOT, digest, ply, table
from visit import pack, samples

CAT = ROOT/"research/gaussian_splatting/apollo15/station7"


def photo_list():
    photos = []
    for row in table(CAT/"scans.tsv"):
        number = row["id"][-5:]
        if not "11670" <= number <= "11674":
            continue
        path = MEDIA/"images/flight/4175"/(row["id"]+".jpg")
        digest(path, row["sha256"])
        thumb = cv2.resize(cv2.imread(str(path)), (960, 960), interpolation=cv2.INTER_AREA)
        ok, jpg = cv2.imencode(".jpg", thumb, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if not ok:
            raise ValueError(path)
        photos.append(dict(number=number, get=row["get"], image=base64.b64encode(jpg).decode()))
    assert len(photos) == 5
    return photos


def draw(model, camera):
    rgb, alpha = rasterize(model, camera)
    image = rgb.permute(1, 2, 0)*255 + (1-alpha[..., None])*gpu([16, 31, 43])
    return image.round().clamp(0, 255).byte().cpu().numpy()


def tour(folder, model, baseline):
    w, h = 1280, 800
    f = h*1.43
    with av.open(str(folder/"FastGS.mp4"), "w") as output:
        stream = output.add_stream("libx264", rate=30)
        stream.width, stream.height, stream.pix_fmt = w, h, "yuv420p"
        stream.options = {"crf": "16", "preset": "fast"}
        for t in np.linspace(0, 2*np.pi, 240, endpoint=False):
            center = np.array([baseline/2 + .37*np.sin(t), -.085*(1-np.cos(t)), .24*(1-np.cos(t))])
            forward = np.array([.12, -.125, 2.22])-center
            forward /= np.linalg.norm(forward)
            right = np.cross([0, 1, 0], forward)
            right /= np.linalg.norm(right)
            pose = np.eye(4)
            pose[:3, :3] = np.stack((right, np.cross(forward, right), forward))
            pose[:3, 3] = -pose[:3, :3] @ center
            frame = draw(model, (gpu(pose), gpu(center), w, h, f, f, w/2, h/2))
            if t == 0:
                cv2.imwrite(str(folder/"FastGS.jpg"), frame[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 95])
            for packet in stream.encode(av.VideoFrame.from_ndarray(frame, format="rgb24")):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)


def publish(out):
    xyz, original, flags, xy, baseline = samples(OUT/"genesis")
    extra = np.vstack([np.load(out/f"extra{n}.npy") for n in (4, 5)])
    rgb = np.load(out/"wide5.npy")
    xyz = np.vstack([xyz, extra[:, :3]])
    flags = np.concatenate([flags, np.full(len(extra), 5, dtype="u1")])
    assert len(rgb) == len(xyz)
    html = Path(__file__).with_name("visit.html").read_text(encoding="utf8")
    html = html.replace("PHOTO_LIST", json.dumps(photo_list())).replace("BASELINE", str(baseline))
    encoded = base64.b64encode(original.tobytes()).decode()
    html = html.replace("const originalRGB=null;", f"const originalRGB=Uint8Array.from(atob('{encoded}'),c=>c.charCodeAt(0));")
    html = html.replace("CLOUD_DATA", pack(xyz, rgb, flags)).replace("FOCAL_PX", str(F))
    html = html.replace("Genesis Rock sampling site", "Genesis Rock · FastGS comparison")
    (out/"FastGS.html").write_text(html, encoding="utf8", newline="\n")
    axes = np.broadcast_to(np.eye(3), (len(xyz), 3, 3))
    ply(out/"FastGS.ply", xyz, axes, (1.65*xyz[:, 2:]/F).repeat(3, axis=1), rgb)
    np.savez_compressed(out/"support.npz", original_xy=xy.astype("<u2"), flags=flags,
                        extra=extra, original_rgb=original, trained_rgb=rgb)
    tour(out, initialize(xyz, rgb), baseline)
    with av.open(str(out/"FastGS.mp4")) as movie:
        assert sum(1 for _ in movie.decode(video=0)) == 240
    print(len(xyz), "splats, 240 frames")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT/"fastgs-wide")
    publish(parser.parse_args().out)
