"""Check which Apollo 15 Station 7 photographs can share a COLMAP scene."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil

import cv2
import numpy as np
import pycolmap as pc

from hadley_scene import EVIDENCE, MEDIA, OUT, RAW, table
from genesis import F, SIZE

BASE = OUT / "station7"
GENESIS = Path(__file__).resolve().parent / "apollo15/genesis.json"


def shots():
    rows = [r for r in table(EVIDENCE/"exposures.tsv") if "145:25:00" <= r["get"] < "146:10:00"]
    expected = {f"AS15-86-{n}" for n in range(11662, 11695)} | {f"AS15-90-{n}" for n in range(12201, 12237)}
    if {r["id"] for r in rows} != expected or len(rows) != len(expected):
        raise ValueError("Station 7 photo window changed")
    return rows


def save(path, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def prepare(work):
    images, masks = work/"images", work/"masks"
    for folder in (images, masks):
        folder.mkdir(exist_ok=True, parents=True)
    grid72 = json.loads(GENESIS.read_bytes())["checks"][0]["camera"]
    u = abs((np.arange(SIZE)-SIZE/2) / (SIZE*.1804))
    d = abs(u-np.round(u))
    cross = (np.minimum.outer(d, d) < .022) & (np.maximum.outer(d, d) < .135)
    common = (np.maximum.outer(u, u) < 2.52) & ~cross
    summary = []
    for row in shots():
        name = row["id"]
        with np.load(RAW/"survey"/(name+".npz")) as scan:
            grid, count = scan["grid"], int(scan["count"])
            if str(scan["sha"]) != row["sha256"]:
                raise ValueError(name)
        if name == grid72["id"]:
            grid, count = np.array(grid72["grid"]), grid72["marks"]
        if count < 7:
            raise ValueError(name)
        path = MEDIA/"images/flight/4175"/(name+".jpg")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise ValueError(path)
        src = cv2.imdecode(np.frombuffer(data, "u1"), cv2.IMREAD_COLOR)
        mat = np.column_stack([grid[:2].T/(SIZE*.1804), grid[2]])
        mat *= np.array(src.shape[1::-1])[:, None]/4000
        mat[:, 2] -= mat[:, :2] @ np.full(2, SIZE/2)
        pix = cv2.warpAffine(cv2.GaussianBlur(src, (5, 5), 1.1), mat, (SIZE, SIZE),
                             flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        gray = cv2.cvtColor(pix, cv2.COLOR_BGR2GRAY)
        support = common & (gray > 14) & (gray < 251)
        if not cv2.imwrite(str(images/(name+".jpg")), pix, [cv2.IMWRITE_JPEG_QUALITY, 96]):
            raise OSError(name)
        if not cv2.imwrite(str(masks/(name+".jpg.png")), support.astype("u1")*255):
            raise OSError(name)
        summary.append(dict(id=name, get=row["get"], crosses=count, sha256=row["sha256"],
                            source_from_normalized=json.dumps(mat.round(9).tolist())))
    save(work/"scans.tsv", summary)


def contrast(work):
    """Second look at the ten down-Sun views. Enhanced pixels are for matching only."""
    target = work/"contrast"
    (target/"images").mkdir(parents=True)
    (target/"masks").mkdir()
    for n in range(12223, 12233):
        name = f"AS15-90-{n}.jpg"
        im = cv2.imread(str(work/"images"/name), 0).astype("f")
        local = cv2.GaussianBlur(im, (0, 0), 5)
        high = np.clip((im-local)*5 + 125, 0, 255).astype("u1")
        if not cv2.imwrite(str(target/"images"/name), high, [cv2.IMWRITE_JPEG_QUALITY, 98]):
            raise OSError(name)
        shutil.copyfile(work/"masks"/(name+".png"), target/"masks"/(name+".png"))
    match(target)
    solve(target)


def match(work):
    db = work/"features.db"
    if db.exists():
        raise FileExistsError("Use an empty output directory for a fresh match")
    reader = pc.ImageReaderOptions(camera_model="PINHOLE", camera_params=f"{F},{F},720.5,720.5",
                                   mask_path=work/"masks")
    ext = pc.FeatureExtractionOptions(num_threads=6)
    ext.sift.max_num_features = 6000
    pc.extract_features(db, work/"images", camera_mode=pc.CameraMode.SINGLE, reader_options=reader,
                        extraction_options=ext, device=pc.Device.cpu)
    print("Features extracted", flush=True)
    pc.match_exhaustive(db, matching_options=pc.FeatureMatchingOptions(num_threads=8), device=pc.Device.cpu)
    print("Matches done", flush=True)


def solve(work):
    path = work/"models"
    path.mkdir()
    options = pc.IncrementalPipelineOptions(min_model_size=3, max_model_overlap=2,
                                            ba_refine_focal_length=False, ba_refine_extra_params=False,
                                            num_threads=6, random_seed=15)
    options.mapper.init_min_tri_angle = 4
    options.mapper.abs_pose_refine_focal_length = False
    options.mapper.abs_pose_refine_extra_params = False
    options.triangulation.ignore_two_view_tracks = False
    models = pc.incremental_mapping(work/"features.db", work/"images", path, options=options)
    for i, m in models.items():
        print(i, m.num_points3D(), sorted(im.name[-9:-4] for im in m.images.values()), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=BASE)
    parser.add_argument("steps", nargs="+", choices=["prepare", "match", "solve", "contrast"])
    args = parser.parse_args()
    cv2.setNumThreads(3)
    pc.logging.minloglevel = pc.logging.WARNING
    for step in args.steps:
        {"prepare": prepare, "match": match, "solve": solve, "contrast": contrast}[step](args.out.resolve())
