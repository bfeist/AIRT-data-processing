"""Fuse directly measured and explicitly labelled interpolated near-field splats."""
import json
import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.optimize import least_squares

from fit_genesis import fit, gpu, initialize, pixels
from hadley_scene import ply
from spur import BASE, DEST, POSES, W, c, f, camera, cameras

# Approximate subject bounds in the 512-square normalized inspection sheets.
# Keep the distant slope out of missing regions around wheels and crew.
SUBJECT = {
    12215: [(460,178),(512,115),(512,299),(482,281),(458,229)],
    12216: [(365,254),(380,216),(415,195),(432,191),(436,145),(474,120),(480,105),
            (512,97),(512,276),(490,278),(471,311),(442,331),(409,327),(376,306)],
    12217: [(182,220),(194,185),(235,173),(252,140),(288,124),(329,106),(340,68),(355,108),
            (391,127),(397,190),(423,202),(447,167),(512,153),(512,295),(302,252),
            (285,281),(253,299),(222,301),(194,279)],
    12218: [(0,181),(67,184),(77,159),(88,194),(121,201),(137,275),(180,287),(202,241),
            (229,239),(246,135),(258,234),(272,238),(260,278),(300,308),(331,285),(379,300),
            (401,224),(347,188),(345,151),(372,111),(415,104),(461,130),(512,153),
            (512,405),(437,391),(416,442),(384,463),(337,465),(292,446),(269,412),
            (263,367),(55,338),(0,305)],
    12219: [(0,272),(35,250),(58,250),(82,260),(122,251),(150,266),(151,210),(178,181),
            (99,136),(103,95),(154,61),(201,77),(216,118),(281,129),(302,197),
            (287,254),(239,280),(267,339),(276,380),(239,386),(211,372),(176,395),
            (150,420),(89,429),(40,409),(0,404)],
    12220: [(0,80),(78,110),(162,144),(174,213),(156,275),(117,295),(159,377),
            (76,380),(0,451)]
}


def depth_map(n, eye, dep):
    y, x = np.mgrid[:W, :W].astype("f")
    ray = np.stack(((x+.5-c)/f,(y+.5-c)/f,np.ones_like(x)),2) @ camera(POSES[n]).astype("f")
    subject = np.zeros((W,W),"u1")
    if n in SUBJECT:
        cv2.fillPoly(subject,[np.rint(np.array(SUBJECT[n])*W/512).astype("i")],1)
    subject = subject.astype(bool)
    d = dep[...,0]
    measured = d > 0
    # Estimate one ground plane per film frame from well-supported near soil.
    soil = measured & ~subject & (ray[...,2] < -.12) & (d < 7)
    pts = (ray[soil]*d[soil,None])[::9].astype(float)
    coeff = least_squares(lambda p:pts @ p+1, [0,0,1.], loss="soft_l1",f_scale=.06).x
    plane = -1/np.minimum(ray @ coeff, -.01)
    solid = measured & (abs(d/plane-1)<.23) & ~subject
    hard = measured & subject & (d>2.) & (d<6.)
    depth = np.zeros_like(d)
    flags = np.zeros_like(subject,dtype="u1")
    for hit, region, radius in [(solid, ~subject, 60), (hard, subject, 38)]:
        if not hit.any():
            continue
        distance, nearest = distance_transform_edt(~hit,return_indices=True)
        sampled = d[tuple(nearest)]
        median = cv2.medianBlur(sampled,5)
        stable = hit & (abs(median/d.clip(.01)-1) < .045)
        support = region & (distance<=radius)
        # Ground interpolation carries the residual around the fitted slope.
        if region is subject:
            if n == 12218:
                # The centre of the chassis is seen only once. Carry depth
                # inward from each measured end, never assign stereo status.
                middle = region & (x>210) & (x<460) & (y>380) & (distance<116)
                support |= middle
                left, right = (hard & (x>180) & (x<310) & (y>380),
                               hard & (x>430) & (x<510) & (y>420))
                if left.any() and right.any():
                    lerp = np.clip((x-255)/205,0,1)
                    z = np.median(d[left])*(1-lerp)+np.median(d[right])*lerp
                    weight = np.where(middle, np.clip(distance/23,0,1),0)
                    median = median*(1-weight)+z*weight
            interp = cv2.GaussianBlur(median,(0,0),2)
        else:
            ratio = np.clip((d/plane)[tuple(nearest)],.8,1.2)
            interp = plane*cv2.GaussianBlur(ratio,(0,0),3)
        depth[support] = interp[support]
        flags[support] = 2
        depth[stable] = d[stable]
        flags[stable] = 1
    # Allow the strongest anchored exposure on the frame boundary. Don't extend
    # into black film edges, artificial borders or the sky.
    okay = (depth > 1.45) & (depth < 9.) & (np.maximum(abs(x-c),abs(y-c))<342)
    if n == 12215:
        # A partial tire in the right margin otherwise lands on the soil.
        okay &= (x < 510) | (y > 410)
    if n == 12216:
        okay &= (x < 497) | (y > 487)
    if n == 12220:
        okay &= ~subject & (x>235)
    if n == 12218:
        okay &= ~subject | (x<610)
    if n == 12219:
        okay &= ~subject | (x>63)
    flags[~okay] = 0
    return eye+ray*depth[...,None], depth, flags, subject, coeff


def model_for(xyz, rgb, sigma):
    model = initialize(np.ones_like(xyz),rgb)
    model[0], model[1] = gpu(xyz), gpu(np.log(sigma[:,None].repeat(3,1)))
    return model


def run():
    poses = json.loads((DEST/"poses.json").read_bytes())
    centers = {int(k): np.array(v) for k,v in poses["centers"].items()}
    data = cameras(centers)
    sheets, rows, planes = {}, [], {}
    with np.load(DEST/"depth.npz") as source:
        for n, eye in centers.items():
            m = source[str(n)]
            pts, depth, flags, subject, coeff = depth_map(n,eye,m)
            planes[n] = coeff.tolist()
            col = data[n][1].permute(1,2,0).cpu().numpy()
            # Do not use black film or unexposed values to extrapolate edges.
            flags[(col.mean(2)<.036)&(flags==2)] = 0
            valid = flags>0
            data[n] = (*data[n][:2], data[n][2] & gpu(valid).bool())
            y,x = np.nonzero(valid)
            block = np.column_stack([pts[valid],col[valid]*255,depth[valid]*1.04/f,
                                     flags[valid],subject[valid],np.full(len(y),n),x,y,m[valid,2]])
            rows.append(block.astype("f"))
            sheets[n] = cv2.resize((col[...,::-1]*np.where(valid,255,0)[...,None]).astype("u1"),(300,300))
    records = np.concatenate(rows)
    # Prefer observations with reciprocal depth to fills in the same voxel.
    order = np.argsort(records[:,7],kind="stable")
    _, keep = np.unique(np.rint(records[order,:3]/.005).astype("i"),axis=0,return_index=True)
    records = records[order[keep]]
    xyz, rgb, sigma = records[:,:3].copy(), records[:,3:6], records[:,6]
    print("Cloud",len(records),np.bincount(records[:,7].astype(int)),flush=True)
    model = model_for(xyz,rgb,sigma)
    trained = fit(model,data,6)
    colours = pixels(trained)
    np.savez_compressed(DEST/"cloud.npz",observations=records,rgb=colours)
    ply(DEST/"Spur.ply",xyz,np.broadcast_to(np.eye(3),(len(xyz),3,3)),sigma[:,None].repeat(3,1),colours)
    report = dict(count=len(records),paired=int((records[:,7]==1).sum()),planes=planes)
    (DEST/"cloud.json").write_text(json.dumps(report,indent=2)+"\n",newline="\n")
    cv2.imwrite(str(DEST/"sheets.jpg"),np.vstack([np.hstack([sheets[k] for k in range(n,n+3)]) for n in (12214,12217,12220)]))


if __name__=="__main__":
    run()
