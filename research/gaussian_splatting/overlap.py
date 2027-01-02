"""Audit Station 7 image links and export separate LichtFeld trial folders."""

import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import shutil

import cv2
import numpy as np
import pycolmap as pc

from station7_colmap import BASE, F, SIZE, GENESIS, save, shots


def number(name):
    return int(Path(name).stem[-5:])


def audit(work):
    db = pc.Database.open(work/"features.db")
    files = {i.image_id: i.name for i in db.read_all_images()}
    pairs = []
    for i, j in combinations(sorted(files, key=files.get), 2):
        pair = tuple(sorted([i, j]))
        if not db.exists_two_view_geometry(*pair):
            raise ValueError(f"Incomplete match run {pair}")
        pairs.append(dict(first=number(files[i]), second=number(files[j]),
                          inliers=len(db.read_two_view_geometry(*pair).inlier_matches)))
    db.close()
    save(work/"pairs.tsv", pairs)
    return pairs


def report(work):
    pairs = audit(work)
    models, cameras, assigned = [], [], set()
    for d in sorted((work/"models").iterdir()):
        model = pc.Reconstruction(d)
        if not model.is_valid():
            raise ValueError(d)
        names = sorted(number(i.name) for i in model.images.values())
        assigned.update(names)
        tracks = Counter(p.track.length() for p in model.points3D.values())
        for im in sorted(model.images.values(), key=lambda im: im.name):
            cameras.append(dict(scene=d.name, frame=number(im.name), observations=im.num_points3D,
                                center=json.dumps(im.projection_center().round(6).tolist()),
                                world_to_camera=json.dumps(im.cam_from_world().matrix().round(8).tolist())))
        models.append(dict(scene=d.name, views=len(names), frames=",".join(map(str, names)),
                           points=model.num_points3D(), multi=model.num_points3D()-tracks[2],
                           mean_error_px=round(model.compute_mean_reprojection_error(), 4)))
    if models:
        save(work/"models.tsv", models)
        save(work/"poses.tsv", cameras)
    print("Pairs", len(pairs), ">=30", sum(p["inliers"] >= 30 for p in pairs))
    print("Distinct registrations", len(assigned), "missing",
          sorted({number(f.name) for f in (work/"images").glob("*.jpg")}-assigned))


# Conservative exclusions drawn on normalized 188-pixel contact frames.
# The pedestal, tool, crew and shadows change after collection.
EXCLUDE = {
    11672: [[(0, 90), (60, 85), (60, 53), (141, 53), (141, 79), (188, 83), (188, 188), (0, 188)]],
    11673: [[(0, 0), (188, 0), (188, 53), (127, 51), (127, 96), (56, 96), (56, 53), (0, 47)]],
    11674: [[(0, 0), (188, 0), (188, 61), (122, 66), (122, 113), (47, 113), (47, 75), (0, 73)]],
}
GEN_FRAMES = set(range(11670, 11675))


def export(work, scene, model, masked=False):
    dest = work/"datasets"/scene
    folder = dest/"sparse/0"
    folder.mkdir(parents=True, exist_ok=True)
    (dest/"images").mkdir(exist_ok=True)
    (dest/"masks").mkdir(exist_ok=True)
    if {f.name for f in (dest/"images").iterdir()} - {im.name for im in model.images.values()}:
        raise ValueError("Unexpected photos in the export directory")
    visuals = []
    for im in sorted(model.images.values(), key=lambda im: im.name):
        name = im.name
        shutil.copyfile(work/"images"/name, dest/"images"/name)
        mask = cv2.imread(str(work/"masks"/(name+".png")), 0)
        if masked:
            for polygon in EXCLUDE.get(number(name), []):
                cv2.fillPoly(mask, [np.rint(np.array(polygon)*SIZE/188).astype("i")], 0)
            # Remove masked observations from the sparse seed as well as the loss.
            for index in list(im.get_observation_point2D_idxs()):
                x, y = im.point2D(index).xy.astype(int)
                if not mask[y, x]:
                    model.delete_observation(im.image_id, index)
            view = cv2.imread(str(dest/"images"/name))
            view[mask == 0] = (53, 36, 20)
            visuals.append(cv2.resize(view, (300, 300), interpolation=cv2.INTER_AREA))
        if not cv2.imwrite(str(dest/"masks"/(Path(name).stem+".png")), mask):
            raise OSError(name)
    if masked:
        cv2.imwrite(str(work/"genesis_masks.jpg"), np.hstack(visuals))
    model.update_point_3d_errors()
    model.write_binary(folder)
    check = pc.Reconstruction(folder)
    if (not check.is_valid() or check.num_reg_images() != model.num_reg_images()
            or check.num_points3D() != model.num_points3D()):
        raise ValueError(scene)
    for im in check.images.values():
        assert cv2.imread(str(dest/"images"/im.name)).shape[:2] == (SIZE, SIZE)
        assert cv2.imread(str(dest/"masks"/(Path(im.name).stem+".png")), 0).shape == (SIZE, SIZE)
    if masked:
        ids = {i.image_id for i in check.images.values() if number(i.name) in (11670, 11671)}
        seen = Counter(len(ids & {e.image_id for e in pt.track.elements}) for pt in check.points3D.values())
        centers = [i.projection_center() for i in check.images.values()]
        print("Original camera count per track", seen, "widest baseline (m)",
              max(np.linalg.norm(a-b) for a, b in combinations(centers, 2)))
        for pt in check.points3D.values():
            for e in pt.track.elements:
                im = check.image(e.image_id)
                uv = im.point2D(e.point2D_idx).xy
                if np.linalg.norm(im.project_point(pt.xyz)-uv) > 4.01:
                    raise ValueError("Check reprojection outlier")
    return dict(dataset=scene, views=check.num_reg_images(), points=check.num_points3D(),
                multi=sum(p.track.length() >= 3 for p in check.points3D.values()),
                mean_px=round(check.compute_mean_reprojection_error(), 4))


def trial_controls(work, model):
    # Transform the five-view solution into the earlier rectified 11671 coordinates.
    local = json.loads(GENESIS.read_bytes())
    left = model.find_image_with_name("AS15-86-11671.jpg")
    right = model.find_image_with_name("AS15-86-11670.jpg")
    origin = left.projection_center()
    factor = local["baseline_m"]/np.linalg.norm(right.projection_center()-origin)
    rot = np.array(local["rectification"]) @ left.cam_from_world().rotation.matrix()
    model.transform(pc.Sim3d(factor, pc.Rotation3d(rot), -factor*rot @ origin))

    # Manual observations in normalized 1440 images. Hub, chart, back and right
    # foot in Scott's order, then tip. Reserve the bright sample for a check.
    obs = {12227: [[802, 373], [812, 526], [739, 482], [937, 445], [804, 228], [690, 516]],
           12228: [[639, 582], [628, 683], [607, 656], [742, 640], [640, 480], [535, 672]]}
    from genesis import K
    controls = np.array(local["hardware_m"])
    # Registered stereo.npz point (730,460) on the bright rock in rectified 11671.
    sample = np.array([.01403541, -.36492061, 2.22409785])
    records = []
    for frame, clicks in obs.items():
        picks = np.float64(clicks)
        ok, rv, t = cv2.solvePnP(controls, picks[:5], K, None, flags=cv2.SOLVEPNP_SQPNP)
        if not ok:
            raise ValueError(frame)
        pred = cv2.projectPoints(np.vstack([controls, sample]), rv, t, K, None)[0][:, 0]
        residual = np.linalg.norm(pred-picks, axis=1)
        rotation = cv2.Rodrigues(rv)[0]
        records.append(dict(frame=frame, picks=clicks, predicted=pred.round(3).tolist(),
                            control_rms_px=float(np.sqrt(np.mean(residual[:5]**2))),
                            sample_error_px=float(residual[5]), center_m=(-rotation.T @ t).ravel().tolist(),
                            world_to_camera=np.c_[rotation, t].tolist()))
    detail = dict(hardware_m=controls.tolist(), check_m=sample.tolist(), candidates=records,
                  scott_centres_m={i.name: i.projection_center().tolist() for i in model.images.values()})
    (work/"controls.json").write_text(json.dumps(detail, indent=2)+"\n", newline="\n")
    db = pc.Database.open(work/"features.db")
    for filename, mag, frames in [("irwin", 90, (12227, 12228)), ("tripod", 86, (11670, 11676))]:
        ids = [db.read_image_with_name(f"AS15-{mag}-{n}.jpg").image_id for n in frames]
        indices = db.read_two_view_geometry(*ids).inlier_matches
        xy = np.hstack([db.read_keypoints(i)[idx, :2] for i, idx in zip(ids, indices.T)])
        labels = [axis+str(n)[-2:] for n in frames for axis in "xy"]
        with (work/(filename+".tsv")).open("w", newline="\n") as f:
            np.savetxt(f, xy, delimiter="\t", fmt="%.3f", header="\t".join(labels), comments="")
    db.close()


def packages(work):
    results = []
    for d in sorted((work/"models").iterdir()):
        m = pc.Reconstruction(d)
        frames = sorted(number(i.name) for i in m.images.values())
        if m.num_points3D() < 100:
            continue
        if set(frames) == GEN_FRAMES:
            trial_controls(work, m)
            results.append(export(work, "Genesis-static", m, masked=True))
        else:
            results.append(export(work, f"review-{frames[0]}-{frames[-1]}", m))
    save(work/"datasets.tsv", results)
    shutil.make_archive(str(work/"Genesis-static"), "zip", work/"datasets", "Genesis-static")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=BASE)
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    report(args.out)
    if args.export:
        packages(args.out)
