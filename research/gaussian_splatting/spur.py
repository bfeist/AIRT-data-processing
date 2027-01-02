"""Reconstruct the rover sector directly from overlapping Irwin exposures."""
import json
from pathlib import Path

import cv2
import numpy as np
import pycolmap as pc
from scipy.optimize import least_squares

from station_pan import BASE, directions, camera
from hadley_scene import OUT

DEST = OUT/"spur"
POSES = directions()
F = 1440*.1804*POSES[12217][3]/10


def rays(n, uv):
    return np.column_stack(((uv-720.5)/F, np.ones(len(uv)))) @ camera(POSES[n])


def solve(a, b, uv, ij):
    u, v = rays(a, uv[a][ij[:, 0]]), rays(b, uv[b][ij[:, 1]])
    normal = np.cross(u, v)
    normal /= np.linalg.norm(normal, axis=1)[:, None]+1e-10
    def err(d):
        d = d/np.linalg.norm(d)
        return (normal @ d) * np.linalg.norm(np.cross(u, v), axis=1)*F
    step = np.linalg.svd(normal, full_matrices=False)[2][-1]
    step = least_squares(err, step, loss="cauchy", f_scale=.7).x
    step /= np.linalg.norm(step)
    system = np.stack((u, -v), axis=2)
    depths = np.linalg.pinv(system) @ step
    if np.median(depths[:, 0]) < 0:
        depths, step = -depths, -step
    residual = abs(err(step))
    keep = (residual < 1.8) & (depths.min(1) > 1) & (depths.max(1) < 200)
    return step, depths[keep], ij[keep], residual


def poses():
    db = pc.Database.open(BASE/"features.db")
    ids = {int(i.name[-9:-4]): i.image_id for i in db.read_all_images()}
    uv = {n: db.read_keypoints(ids[n])[:, :2] for n in range(12212, 12223)}
    prev, ratios, steps, stats = {}, {}, {}, {}
    for a in range(12212, 12222):
        b = a+1
        matches = db.read_two_view_geometry(ids[a], ids[b]).inlier_matches
        step, z, ij, residual = solve(a, b, uv, matches)
        ratio = [prev[i]/d for (i, j), (d, e) in zip(ij, z) if i in prev]
        prev = {j:e for (i, j), (d, e) in zip(ij, z)}
        steps[a] = step
        if ratio:
            ratios[a] = np.median(ratio)
        stats[a] = dict(matches=len(matches), used=len(ij), median_px=float(np.median(residual)),
                        ties=len(ratio), relative=float(ratios[a]) if ratio else None)
        # Estimate a scale from the apparent vertical wheel diameter, separately
        # for the two track chains either side of the break at 12218.
        if a in (12216, 12218):
            n, x, y, height = ((12217, 232, 243, 117) if a == 12216 else (12218, 357, 393, 148))
            pix = uv[n][ij[:, n-a]]*512/1440
            mask = np.linalg.norm(pix-[x, y], axis=1) < 56
            scale = .78*F*(512/1440)/height/np.median(z[mask, n-a])
            stats[a]["wheel_scale"] = float(scale)
            stats[a]["wheel_points"] = int(mask.sum())
    db.close()
    lengths = {a:stats[a]["wheel_scale"] for a in (12216,12218)}
    for a in range(12215, 12211, -1):
        lengths[a] = lengths[a+1]/ratios[a+1]
    for a in (12217, 12219, 12220, 12221):
        lengths[a] = lengths[a-1]*ratios[a]
    centers = {12212:np.zeros(3)}
    for a in steps:
        centers[a+1] = centers[a]+lengths[a]*steps[a]
    o = centers[12217]
    centers = {n:v-o for n,v in centers.items()}
    hubs = [centers[n]+rays(n, np.array([[x,y]])*1440/512)[0]*(.78*F*512/1440/h)
            for n,x,y,h in [(12217,232,243,117),(12218,357,393,148)]]
    check = float(np.linalg.norm(hubs[0]-hubs[1]))
    result = dict(pairs=stats, centers={n:x.tolist() for n,x in centers.items()},
                  hubs=[p.tolist() for p in hubs], hub_spacing=check)
    print("Wheelbase check",check, "vs 2.286", result["hubs"])
    (DEST/"poses.json").write_text(json.dumps(result,indent=2)+"\n",newline="\n")
    return centers


W = 720
f, c = F/2, 720.5/2


def cameras(centers):
    from fit_genesis import gpu
    data = {}
    for n, eye in centers.items():
        r = camera(POSES[n])
        matrix = np.eye(4)
        matrix[:3] = np.column_stack([r, -r@eye])
        name = f"AS15-90-{n}.jpg"
        image = cv2.resize(cv2.imread(str(BASE/"images"/name)), (W,W), interpolation=3)
        mask = cv2.resize(cv2.imread(str(BASE/"masks"/(name+".png")), 0), (W,W), interpolation=3)
        data[n] = ((gpu(matrix),gpu(eye),W,W,f,f,c,c),gpu(image[...,::-1].transpose(2,0,1))/255,gpu(mask>240).bool())
    return data


def dense(data):
    from station_depth import sweep, reciprocal
    results = {n: np.zeros((W,W,3), "f") for n in data}
    pairs = [(a,a+1) for a in range(12212,12222)]+[(12214,12216),(12215,12217),(12218,12220)]
    for a,b in pairs:
        bounds = (1.55,14) if a >= 12214 else (1.7,25)
        left = sweep(data[a],data[b],bounds,f,c)
        right = sweep(data[b],data[a],bounds,f,c)
        for i,j,u,v in [(a,b,left,right),(b,a,right,left)]:
            ok, corr = reciprocal(u,v,data[i][0],data[j][0])
            depth = ((u[0]-data[i][0][1])@data[i][0][0][2,:3]).cpu().numpy()
            q = corr.cpu().numpy()
            valid = ok.cpu().numpy() & (q > results[i][...,1])
            results[i][valid,0] = depth[valid]
            results[i][valid,1] = q[valid]
            results[i][valid,2] = j
    rows = []
    for i, m in results.items():
        pic = cv2.applyColorMap(np.uint8(255*np.clip(1.5/np.maximum(m[...,0],.1),0,1)),cv2.COLORMAP_TURBO)
        pic[m[...,0]==0] = 0
        print(i, np.count_nonzero(m[...,0]))
        rows.append(cv2.resize(pic,(300,300),interpolation=3))
    cv2.imwrite(str(DEST/"matches.jpg"),np.vstack([np.hstack(rows[k:k+3]) for k in (2,5,8)]))
    np.savez_compressed(DEST/"depth.npz",**{str(k):m for k,m in results.items()})


if __name__=="__main__":
    DEST.mkdir(exist_ok=True)
    dense(cameras(poses()))
