"""Station 7 close-range stereo and displaced camera check. No app writes."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

from hadley_scene import EVIDENCE, MEDIA, OUT, digest, table
from panorama import measure

SIZE = 1440
F = SIZE * .1804 * 6.1
K = np.array([[F, 0, SIZE/2], [0, F, SIZE/2], [0, 0, 1.]])
# Manual hub, chart foot, rear foot, right foot and tip on 1100 square scans.
MARKS = {
    11670: [[844, 274], [592, 450], [856, 360], [972, 564], [914, 36]],
    11671: [[859, 282], [648, 496], [849, 361], [1038, 528], [914, 45]],
}


def read(number):
    name = f"AS15-86-{number}"
    row, = [r for r in table(EVIDENCE / "exposures.tsv") if r["id"] == name]
    path = OUT / "genesis" / f"{number}.jpg"
    if not path.exists():
        path = MEDIA / "images/flight/4175" / f"{name}.jpg"
    digest(path, row["sha256"])
    src = cv2.imread(str(path))
    gray = cv2.resize(cv2.imread(str(path), 0), (4000, 4000))
    try:
        grid, _, _, use = measure(gray)
    except ValueError:
        grid, _, _, use = measure(gray, robust=True)
    transform = np.column_stack([grid[:2].T / (SIZE*.1804), grid[2]]) * (src.shape[0]/4000)
    transform[:, 2] -= transform[:, :2] @ K[:2, 2]
    im = cv2.warpAffine(cv2.GaussianBlur(src, (5, 5), 1.1), transform, (SIZE, SIZE),
                        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    yy, xx = np.indices((SIZE, SIZE))
    delta = abs((np.stack([xx, yy], -1)-SIZE/2)/(SIZE*.1804))
    dist = abs(delta - np.round(delta))
    valid = ((dist.min(2) > .015) | (dist.max(2) > .13)) & (delta.max(2) < 2.55)
    marks = np.array(MARKS.get(number, []), float).reshape(-1, 2)
    marks = np.c_[marks*src.shape[0]/1100, np.ones(len(marks))] @ cv2.invertAffineTransform(transform).T
    info = dict(id=name, sha256=row["sha256"], get_estimate=row["get"], marks=int(use.sum()),
                grid=grid.tolist(), source_from_normalized=transform.tolist())
    return im, valid, marks, info


def features(item):
    im, valid = item[:2]
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    contrast = cv2.createCLAHE(3, (12, 12)).apply(gray)
    keys, desc = cv2.SIFT_create(10000, contrastThreshold=.018).detectAndCompute(
        contrast, (valid & (gray > 28)).astype("u1"))
    return np.array([k.pt for k in keys]), np.sqrt(desc / desc.sum(axis=1, keepdims=True))


def pairs(a, b):
    def match(d, e):
        return {m.queryIdx: m.trainIdx for m, n in cv2.BFMatcher().knnMatch(d, e, k=2)
                if m.distance < .78*n.distance}
    reverse = match(b[1], a[1])
    links = [(i, j) for i, j in match(a[1], b[1]).items() if reverse.get(j) == i]
    i, j = np.array(links).T
    return np.unique(np.c_[a[0][i], b[0][j]], axis=0).reshape(-1, 2, 2).transpose(1, 0, 2)


def rays(x):
    return (x-SIZE/2)/F


def stereo(x, y):
    e, mask = cv2.findEssentialMat(x, y, K, method=cv2.USAC_MAGSAC, threshold=1.25, prob=.999)
    n, r, t, _ = cv2.recoverPose(e, x, y, K, mask=mask)
    if n < 60:
        raise ValueError(f"Only {n} stereo matches")
    a, b = [np.c_[rays(q), np.ones(len(q))] for q in (x, y)]
    keep = mask.ravel() > 0

    def residual(p):
        u = a[keep] @ cv2.Rodrigues(p[:3])[0].T
        plane = np.cross(p[3:], u)
        d = (b[keep]*plane).sum(1)/np.linalg.norm(plane[:, :2], axis=1)
        return np.r_[F*d, (np.linalg.norm(p[3:])-1)*100]

    opt = least_squares(residual, np.r_[cv2.Rodrigues(r)[0].ravel(), t.ravel()], loss="soft_l1", f_scale=.5)
    rot = cv2.Rodrigues(opt.x[:3])[0]
    trans = opt.x[3:] / np.linalg.norm(opt.x[3:])
    return rot, trans, dict(matches=len(x), consensus=n,
                            epipolar_px=np.percentile(abs(opt.fun[:-1]), [50, 95]).tolist())


def triangulate(a, b, r, t):
    xyz = cv2.triangulatePoints(np.eye(3, 4), np.c_[r, t], rays(a).T, rays(b).T)
    return (xyz[:3]/xyz[3]).T


def rectify(item, rot):
    h = K @ rot @ np.linalg.inv(K)
    im = cv2.warpPerspective(item[0], h, (SIZE, SIZE))
    mask = cv2.warpPerspective(item[1].astype("u1"), h, (SIZE, SIZE), flags=cv2.INTER_NEAREST)
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    return im, mask, cv2.createCLAHE(3., (12, 12)).apply(gray)


def disparity(a, b):
    # Include partial overlap at the side of the scan in the search.
    method = cv2.StereoSGBM_create(minDisparity=80, numDisparities=416, blockSize=5,
                                  P1=200, P2=800, uniquenessRatio=8, speckleWindowSize=70,
                                  speckleRange=2, preFilterCap=31, disp12MaxDiff=2,
                                  mode=cv2.STEREO_SGBM_MODE_SGBM_3WAY)
    left, right = [cv2.copyMakeBorder(im, 0, 0, 500, 0, cv2.BORDER_CONSTANT) for im in (a, b)]
    return method.compute(left, right)[:, 500:].astype("f")/16


def dense(a, b, r, t):
    left, right = cv2.stereoRectify(K, None, K, None, (SIZE, SIZE), r, t[:, None])[:2]
    if (right @ t)[0] > -.99:
        raise ValueError("Recheck stereo order")
    ca, ma, ia = rectify(a, left)
    cb, mb, ib = rectify(b, right)
    d = disparity(ia, ib)
    rev = disparity(ib[:, ::-1], ia[:, ::-1])[:, ::-1]
    y, x = np.indices(d.shape, dtype="f")
    xb = x-d

    def warp(img):
        return cv2.remap(img, xb, y, cv2.INTER_LINEAR)

    support = (d >= 80) & (abs(d - warp(rev)) < 1.5) & (ma > 0) & (warp(mb) > 0)
    # Reject coincidences in flat areas and depth changes across large gaps.
    def center(im):
        gray = im.astype("f")
        return gray - cv2.blur(gray, (11, 11))

    u, v = center(ia), warp(center(ib))
    def mean(z):
        return cv2.blur(z*support, (9, 9))
    corr = mean(u*v)/np.sqrt(mean(u*u)*mean(v*v)+1)
    keep = support & (corr > .44) & (mean(1.) > .4)
    smooth = cv2.medianBlur(d, 5)
    keep &= abs(smooth-d) <= 2
    z = F / ((d+smooth)*.5)
    xyz = np.dstack([(x-SIZE/2)/F, (y-SIZE/2)/F, np.ones_like(x)]) * z[:, :, None]
    return xyz, ca, keep, left, cb, ma, mb


def project_local(xyz):
    return xyz[:, :2]/xyz[:, 2:]*F + SIZE/2


def third_view(out, first, xyz, keep, left, number):
    third = read(number)
    x, y = pairs(first, features(third))
    rect = project_local(np.c_[rays(x), np.ones(len(x))] @ left.T)
    u, v = np.rint(rect).astype(int).T
    valid = (u >= 0) & (v >= 0) & (u < SIZE) & (v < SIZE)
    valid[valid] &= keep[v[valid], u[valid]]
    cloud = xyz[v[valid], u[valid]] @ left
    src, target = x[valid], y[valid]
    # Reserve alternate 160 px blocks *before* estimating the check camera.
    train = np.sum(src//160, axis=1) % 2 == 0
    ok, rot, shift, accept = cv2.solvePnPRansac(cloud[train], target[train], K, None,
                                                iterationsCount=1000, reprojectionError=4)
    if not ok or len(accept) < 20:
        raise ValueError("Insufficient camera support")
    rot = cv2.Rodrigues(rot)[0]
    predicted = project_local(cloud @ rot.T + shift.ravel())
    fixed = project_local(np.c_[rays(src), np.ones(len(src))] @ rot.T)
    hom, _ = cv2.findHomography(src[train], target[train], cv2.USAC_MAGSAC, 4)
    planar = cv2.perspectiveTransform(src[:, None], hom)[:, 0]
    err = [np.linalg.norm(pred-target, axis=1) for pred in (predicted, planar, fixed)]
    with (out / f"check{number}.tsv").open("w", newline="\n") as f:
        np.savetxt(f, np.column_stack([src, target, train, *err]), fmt="%.4f", delimiter="\t",
                   header="x71\ty71\tx73\ty73\tfit\tstereo_px\tplane_px\trotation_px", comments="")
    result = dict(camera=third[3], matches=len(x), with_depth=len(src), train=int(train.sum()),
                  inliers=len(accept), test=int((~train).sum()), center_71=(-rot.T @ shift).ravel().tolist())
    for name, d in zip(("stereo", "plane", "rotation"), err):
        result[name] = dict(median_p95=np.percentile(d[~train], [50, 95]).tolist(),
                            within_5_px=int((d[~train] <= 5).sum()))
    return result


def supported_cloud(xyz, rgb, keep, cb, ma, mb, hardware):
    """Bound small holes with neighbouring disparities. Retain the observation class."""
    d = F/xyz[..., 2]
    y, x = np.indices(d.shape, dtype="f")
    flags = keep.astype("u1")
    # Disparity changes with slope. Avoid extending across large depth jumps.
    lo = cv2.erode(np.where(keep, d, 1000), np.ones((17, 17), "u1"))
    hi = cv2.dilate(np.where(keep, d, 0), np.ones((17, 17), "u1"))
    weight = cv2.blur(keep.astype("f"), (17, 17))
    nearby = cv2.blur(d*keep, (17, 17))/np.maximum(weight, .001)
    other = x-nearby
    local = ~keep & (weight > .26) & (hi-lo < 13) & (other > 20)
    have_a = local & (ma > 0)
    have_b = local & (ma == 0) & (cv2.remap(mb, other, y, cv2.INTER_NEAREST) > 0)
    flags[have_a], flags[have_b] = 2, 3
    d[have_a | have_b] = nearby[have_a | have_b]
    rgb[have_b] = cv2.remap(cb, other, y, cv2.INTER_LINEAR)[have_b]

    # Narrow tripod pieces have poor stereo support. Use only their visible
    # outlines in rectified 11671 and the two-view endpoint measurements.
    polylines = [
        [(1187, 351), (1146, 364), (976, 539), (998, 560), (1176, 381)],
        [(1186, 355), (1167, 462), (1170, 462), (1190, 355)],
        [(1208, 364), (1407, 692), (1410, 692), (1211, 364)],
        [(1185, 351), (1194, 351), (1282, 45), (1269, 43)],
    ]
    for i, polygon in enumerate(polylines, 1):
        region = cv2.fillPoly(np.zeros_like(flags), [np.int32(polygon)], 1) > 0
        start, end = project_local(hardware[[0, i]])
        slope = (end-start)/np.sum((end-start)**2)
        f = np.clip((x[region]-start[0])*slope[0] + (y[region]-start[1])*slope[1], 0, 1)
        d[region] = F*((1-f)/hardware[0, 2] + f/hardware[i, 2])
        flags[region] = 4
    z = F/d
    return np.dstack([(x-SIZE/2)*z/F, (y-SIZE/2)*z/F, z]), rgb, flags


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT / "genesis")
    out = parser.parse_args().out
    out.mkdir(exist_ok=True, parents=True)
    cv2.setNumThreads(2)
    cv2.setRNGSeed(15)
    a, b = read(11671), read(11670)
    first, second = features(a), features(b)
    x, y = pairs(first, second)
    r, t, stats = stereo(x, y)
    hardware = triangulate(a[2], b[2], r, t)
    lengths = np.linalg.norm(hardware[1:4] - hardware[0], axis=1)
    scale = .5 / lengths[0]
    print(stats, "Estimated scale and leg lengths", scale, lengths*scale)
    xyz, rgb, keep, left, cb, ma, mb = dense(a, b, r, t)
    stats.update(inputs=[a[3], b[3]], rotation=r.tolist(), translation=t.tolist(),
                 size=SIZE, focal=F, rectification=left.tolist(), baseline_m=scale,
                 legs_m=(lengths*scale).tolist(), picks_1100=MARKS,
                 hardware_m=(hardware @ left.T * scale).tolist(), stereo_pixels=int(keep.sum()))
    stats["checks"] = [third_view(out, first, xyz, keep, left, n) for n in (11672, 11673)]
    for check in stats["checks"]:
        print(check["camera"]["id"], check["test"], check["stereo"], check["plane"])
    xyz, rgb, flags = supported_cloud(xyz, rgb, keep, cb, ma, mb, hardware @ left.T)
    np.savez(out/'stereo.npz', xyz=xyz, rgb=rgb, flags=flags, scale=scale)
    stats["pixel_classes"] = np.bincount(flags.ravel()).tolist()
    print(stats["pixel_classes"])
    (out / "genesis.json").write_text(json.dumps(stats, indent=2, allow_nan=False)+"\n", newline="\n")
    cv2.imwrite(str(out/'support.jpg'), cv2.resize(np.where(flags[...,None]>0,rgb,0),(720,720)))


if __name__ == "__main__":
    main()
