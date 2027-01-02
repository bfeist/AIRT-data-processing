"""Batch dense reciprocal stereo and FastGS colour training for Station 7."""
from itertools import combinations
import json
from pathlib import Path

import cv2
import numpy as np
import pycolmap as pc
import torch
import torch.nn.functional as nn

from fastgs_api import rasterize
from fit_genesis import gpu, fit, initialize, pixels
from genesis import F
from hadley_scene import OUT, ply

BASE = OUT/"station7"
DEST = OUT/"station-wide"
W = 480
FOCAL = F/3
C = 720.5/3


def load(folder):
    rec = pc.Reconstruction(folder/"sparse/0")
    ims = sorted(rec.images.values(), key=lambda i: i.name)
    data, bounds, ids, transforms = {}, {}, {}, {}
    xyz = np.array([p.xyz for p in rec.points3D.values()])
    anchor = max(ims, key=lambda im: im.num_points3D)
    R = anchor.cam_from_world().matrix()[:, :3]
    center = anchor.projection_center()
    scale = np.median((xyz-center) @ R[2])
    for im in ims:
        k = int(im.name[-9:-4])
        rot = im.cam_from_world().matrix()[:, :3] @ R.T
        eye = R @ (im.projection_center()-center)/scale
        matrix = np.eye(4)
        matrix[:3] = np.c_[rot, -rot @ eye]
        transforms[k] = matrix
        ids[k] = {p.point3D_id for p in im.points2D if p.has_point3D()}
        z = [rot[2] @ (R @ (rec.point3D(j).xyz-center)/scale-eye) for j in ids[k]]
        near, far = np.percentile(z, [1, 99])
        bounds[k] = (.85*near, 1.25*far)
        rgb = cv2.resize(cv2.imread(str(folder/"images"/im.name)), (W, W), interpolation=3)
        valid = cv2.imread(str(folder/"masks"/(Path(im.name).stem+".png")), 0)
        valid = cv2.resize(valid, (W, W), interpolation=3) >= 240
        if k in (12233, 12235, 12236):
            valid[:, 250:] = False
        if k in (12218, 12219, 12220):
            valid[:, {12218: 325, 12219: 95, 12220: 0}[k]:{12218: 480, 12219: 320, 12220: 170}[k]] = False
        cam = (gpu(matrix), gpu(eye), W, W, FOCAL, FOCAL, C, C)
        data[k] = cam, gpu(rgb[..., ::-1].transpose(2, 0, 1))/255, gpu(valid).bool()
    pairs = sorted([(len(ids[a] & ids[b]), a, b) for a, b in combinations(data, 2)], reverse=True)
    chosen = set()
    for a in data:
        best = [p for p in pairs if a in p[1:] and p[0] >= 25]
        chosen.update(best[:2])
    return data, bounds, sorted(chosen, reverse=True), int(anchor.name[-9:-4]), scale


def smooth(z, k=7):
    return nn.avg_pool2d(nn.avg_pool2d(z, (1, k), 1, (0, k//2)), (k, 1), 1, (k//2, 0))


def sweep(first, second, limits, f=FOCAL, c=C):
    width = first[0][2]
    cam, rgb, mask = first
    other, dst, good = second
    v = torch.arange(width, device="cuda")+.5
    y, x = torch.meshgrid(v, v, indexing="ij")
    rays = torch.stack(((x-c)/f, (y-c)/f, torch.ones_like(x)), -1) @ cam[0][:3, :3]
    direction = rays @ other[0][:3, :3].T
    t = other[0][:3, :3] @ (cam[1]-other[1])
    ref = rgb.mean(0)[None]
    ref = ref-smooth(ref, 11)
    target = dst.mean(0)[None]
    signal = torch.stack([target-smooth(target, 11), good[None].float()], 1)
    inv = torch.linspace(1/limits[1], 1/limits[0], 160, device="cuda")
    power = smooth(ref.square()*mask)
    costs = []
    for dp in inv.split(32):
        q = direction[None]+dp[:, None, None, None]*t
        uv = (q[..., :2]/q[..., 2:]*f+c)*2/width-1
        grey, usable = nn.grid_sample(signal.expand(len(dp), -1, -1, -1), uv, align_corners=False).unbind(1)
        ok = mask & (usable > .95) & (q[..., 2] > 0)
        cross = smooth(grey*ref*ok)
        norm = (power*smooth(grey.square()*ok)+1e-10).sqrt()
        costs.append(torch.where(ok & (smooth(ok.float()) > .6), cross/norm, -1.))
    cost = torch.cat(costs)
    top, idx = cost.max(0)
    keep = (top > .65) & (idx > 0) & (idx < len(inv)-1)
    depth = 1/inv[idx]
    # Smooth isolated spikes only to determine validity. Retain measured depth.
    d = depth.cpu().numpy()
    keep &= (gpu(cv2.medianBlur(d, 5))/depth-1).abs() < .025
    return cam[1]+rays*depth[..., None], keep, top


def reciprocal(src, dst, cam, other):
    width, _, focal, _, center, _ = other[2:]
    xyz, valid, corr = src
    q = (xyz-other[1]) @ other[0][:3, :3].T
    uv = q[..., :2]/q[..., 2:]*focal+center
    x, y = uv.long().clamp(0, width-1).unbind(-1)
    match = dst[0][y, x]
    distance = (xyz-cam[1]).norm(dim=-1)
    sep = torch.linalg.cross(xyz-cam[1], xyz-other[1]).norm(dim=-1)/distance/(xyz-other[1]).norm(dim=-1)
    ok = (valid & dst[1][y, x] & ((xyz-match).norm(dim=-1) < .014*distance)
          & (sep > .022) & (uv >= 0).all(-1) & (uv < width).all(-1))
    neighbours = smooth(ok.float()[None], 5)[0]
    return ok & (neighbours > .32), corr


def metrics(model, data):
    result = {}
    for k, (cam, target, mask) in data.items():
        rgb, alpha = rasterize(model, cam)
        valid = mask & (alpha >= .98)
        error = (rgb[:, valid]/alpha[valid]-target[:, valid]).abs().mean()
        result[k] = [int(mask.sum()), int(valid.sum()), round(float(error)*255, 3) if valid.any() else None]
    return result


def build(folder, reserve=False, held_frame=None):
    data, bounds, pairs, anchor, scale = load(folder)
    key = str(min(data))
    report = dict(frames=list(data), anchor=anchor, scale=scale, pairs=[], points=0)
    if reserve:
        # Retain the strongest pair, withhold the best linked remaining exposure.
        held = held_frame or max((k for k in data if k not in pairs[0][1:]),
                   key=lambda k: sum(n for n, a, b in pairs if k in (a, b)))
        test = {held: data.pop(held)}
        report["held"] = held
        pairs = [p for p in pairs if held not in p[1:]]
    best = {k: torch.zeros((W, W), device="cuda") for k in data}
    cloud = {k: torch.zeros((W, W, 4), device="cuda") for k in data}
    for count, a, b in pairs:
        f = sweep(data[a], data[b], bounds[a])
        r = sweep(data[b], data[a], bounds[b])
        record = [a, b, count]
        for i, j, s, d in [(a, b, f, r), (b, a, r, f)]:
            ok, quality = reciprocal(s, d, data[i][0], data[j][0])
            take = ok & (quality > best[i])
            best[i][take] = quality[take]
            cloud[i][take] = torch.cat([s[0], torch.full_like(quality[..., None], j)], -1)[take]
            record.append(int(ok.sum()))
        report["pairs"].append(record)
    parts = []
    for k, (cam, rgb, mask) in data.items():
        y, x = torch.where(best[k] > 0)
        if not len(x):
            continue
        obs = cloud[k][y, x]
        z = (obs[:, :3]-cam[1]) @ cam[0][2, :3]
        parts.append(torch.column_stack((obs, rgb[:, y, x].T, torch.full_like(x, k), x, y, z, best[k][y, x])))
    if parts:
        rows = torch.cat(parts).cpu().numpy()
        # Thin oversampled overlap while retaining per-point evidence.
        order = np.argsort(-rows[:, -1])
        _, unique = np.unique(np.rint(rows[order, :3]*FOCAL).astype("i"), axis=0, return_index=True)
        rows = rows[order[unique]]
        xyz = rows[:, :3]
        size = rows[:, 10:11]*.99/FOCAL
        sigmas = size.repeat(3, axis=1)
        seed = initialize(np.ones_like(xyz), rows[:, 4:7]*255)
        seed[0] = gpu(xyz)
        seed[1] = gpu(np.log(sigmas))
        report["before"] = metrics(seed, data)
        model = fit(seed, data, 18)
        report["after"] = metrics(model, data)
        rgb = pixels(model)
        report["points"] = len(xyz)
        if not all(torch.isfinite(t).all() for t in model):
            raise ValueError(key)
        if reserve:
            report["test_before"] = metrics(seed, test)[held]
            report["test_after"] = metrics(model, test)[held]
            return report
        np.savez_compressed(DEST/(key+".npz"), observations=rows, rgb=rgb, sigma=size,
                            poses=np.stack([c[0][0].cpu().numpy() for c in data.values()]))
        ply(DEST/(key+".ply"), xyz, np.broadcast_to(np.eye(3), (len(xyz), 3, 3)), sigmas, rgb)
    if reserve:
        return report
    (DEST/(key+".json")).write_text(json.dumps(report, indent=2)+"\n", newline="\n")
    print(key, report["points"], report.get("after"), flush=True)


if __name__ == "__main__":
    import sys
    DEST.mkdir(parents=True, exist_ok=True)
    folders = sorted((BASE/"datasets").iterdir())
    if "--retry" in sys.argv:
        trials = [build(folder, True, k) for folder in folders
                  if folder.name.startswith(("review-11686-", "review-12212-", "review-12218-", "review-12233-"))
                  for k in sorted(int(p.stem[-5:]) for p in (folder/"images").glob("*.jpg"))]
        (DEST/"retry.json").write_text(json.dumps(trials, indent=2)+"\n", newline="\n")
    elif "--reserve" in sys.argv:
        trials = [build(folder, True) for folder in folders]
        (DEST/"reserved.json").write_text(json.dumps(trials, indent=2)+"\n", newline="\n")
    else:
        for folder in folders:
            build(folder)
