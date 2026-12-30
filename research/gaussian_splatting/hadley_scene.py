"""An offline, time-indexed Gaussian surface experiment for Apollo 15 Station 7."""

import argparse
import csv
import json
from pathlib import Path
import sys

import av
import cv2
import numpy as np
from numba import njit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/spatial_media"))
from hadley import CAT, EVIDENCE, OBSERVER, RAW, Stereo, digest, h
from station7 import MEDIA

CLIP = "eva2-genesis"
REGION = "SLDEM2015_512_00N_30N_000_045_FLOAT.IMG"
OUT = ROOT / ".local/gaussian_splatting"


def table(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def pose_at(shot, get, rate):
    """Interpolate inside a single approved run. Never cross a gap."""
    if shot["start"] <= get < shot["end"]:
        for run in shot["runs"]:
            k = round((get - run["start"]) * rate * 4, 8)
            if 0 <= k <= len(run["poses"]) - 1:
                a, b = np.array(run["poses"])[[int(k), int(np.ceil(k))]]
                delta = b[:4] - a[:4]
                delta[0] = (delta[0] + 180) % 360 - 180
                return a[:4] + (k % 1) * delta, [int(a[4]), int(b[4])]
    return None


def scan(cache, number):
    name = f"AS15-90-{number}"
    pano = h.read(EVIDENCE / "panorama.json")
    grid = pano["grids"][number]
    row, = [r for r in table(EVIDENCE / "exposures.tsv") if r["id"] == name]
    photo = cache / "scans" / (name + ".jpg")
    if not photo.exists():
        photo = MEDIA / "images/flight/4175" / photo.name
    digest(photo, grid["sha256"])
    still = cv2.imread(str(photo))
    if still.shape != (4000, 4000, 3) or grid["sha256"] != row["sha256"]:
        raise ValueError("Check scan and camera calibration")
    t = sum(int(n)*s for n, s in zip(row["get"].split(":"), [3600, 60, 1]))
    return still, dict(id=name, get=t, sha256=grid["sha256"], affine=grid["affine"],
                       pose=pano["directions"][number]["pose"])


def sources(cache, index):
    for number in ("12208", "12209"):
        yield scan(cache, number)
    audit = h.read(EVIDENCE / "tv_audit.json")
    digest(index, audit["sha256"])
    shot, = [r for session in h.read(index) for r in session["shots"] if r["id"] == CLIP]
    with (EVIDENCE / "tv_trials.jsonl").open(encoding="utf8") as f:
        clip, = [trial["clip"] for trial in map(json.loads, f) if trial["clip"]["id"] == CLIP]
    web, = [r for r in table(CAT / "video/web.tsv") if r["id"] == CLIP]
    video = cache / clip["file"]
    if not video.exists():
        video = MEDIA / "video" / video.name
    digest(video, web["sha256"])
    if (web["status"] != "approved" or web["simulation"] != "0" or clip["offset"] != 0
            or clip["start"] != float(web["get_start_s"]) or clip["sha256"] != web["sha256"]
            or abs(clip["duration"] * clip["rate"] - 965) > .001):
        raise ValueError("Recheck edit and clock")
    with av.open(str(video)) as f:
        stream = f.streams.video[0]
        for target in (530, 595):
            f.seek(int(target / stream.time_base), stream=stream)
            frame = next(p for p in f.decode(stream) if p.time >= target)
            if frame.time - target > .017 or (frame.width, frame.height) != (720, 480):
                raise ValueError("Check TV timebase and crop")
            get = clip["start"] + frame.time / clip["rate"]
            pose, flags = pose_at(shot, get, clip["rate"])
            image = cv2.resize(frame.to_ndarray(format="bgr24"), (640, 480))
            yield image, dict(id=CLIP, pts=frame.pts, time_base=str(stream.time_base),
                              file_s=frame.time, get=get, start=clip["start"], rate=clip["rate"],
                              sha256=web["sha256"], index_sha256=audit["sha256"],
                              pose=pose.tolist(), flags=flags)


def terrain():
    """Polar sampling in a local east, north, up frame at the trial camera."""
    regional = h.CACHE / "raw" / REGION
    digest(regional, h.read(ROOT / "scripts/horizon_sources.json")["files"][REGION]["sha256"])
    native = np.memmap(regional, "<f4", "r", shape=(15360, 23040))
    for row in table(EVIDENCE / "terrain_sources.tsv"):
        if row["url"].endswith(".IMG") and ("MONSHADLEY1" in row["url"]
                                           or "APOLLO15_2_CONF" in row["url"]):
            digest(RAW / Path(row["url"]).name, row["sha256"])
    mons = Stereo("MONSHADLEY1", "E265N0040")
    valley = Stereo("APOLLO15_2", "E260N0036")
    eye = valley.heights(*np.array(OBSERVER)[:, None])[0].item() + 1.6
    az = np.linspace(22, 48, 1041)[:, None]
    r = np.arange(12000, 27001, 12)
    lon, lat = h.destination(OBSERVER, az, r)
    x, y = h.pixel(lon, lat)
    base = h.sample(native, x, y+15360)*1000 + h.read(CAT / "horizon/results.json")["biasMetres"]
    z, good = mons.heights(lon, lat)
    radius = h.R + np.where(good, z, base)
    if not np.isfinite(radius).all():
        raise ValueError("Missing terrain")
    horizontal = radius * np.sin(r/h.R)
    up = radius * np.cos(r/h.R) - (h.R + eye)
    xyz = np.stack([horizontal*np.sin(np.radians(az)), horizontal*np.cos(np.radians(az)), up], -1)
    # Check for intervening hills in the omitted foreground on these same bearings.
    near = np.r_[np.arange(1, 500), np.arange(500, 12000, 5)]
    obstruction = []
    for strip in np.array_split(az, 20):
        lon, lat = h.destination(OBSERVER, strip, near)
        v, valid = valley.heights(lon, lat)
        x, y = h.pixel(lon, lat)
        regional_z = h.sample(native, x, y+15360)*1000 + h.read(CAT / "horizon/results.json")["biasMetres"]
        heights = np.where(valid | ((near < 1000) & np.isfinite(v)), v, regional_z)
        obstruction.extend(h.elevation_angle(heights, eye, near).max(1))
    return xyz, good, az.ravel(), eye, np.asarray(obstruction)


def visible(elevation):
    """Only a new angular maximum along each outward ray can receive colour."""
    return elevation > np.maximum.accumulate(
        np.pad(elevation[:, :-1], ((0, 0), (1, 0)), constant_values=-np.inf), axis=1)


def camera(pose):
    yaw, pitch, roll = np.radians(pose[:3])
    forward = np.array([np.sin(yaw)*np.cos(pitch), np.cos(yaw)*np.cos(pitch), np.sin(pitch)])
    right = np.array([np.cos(yaw), -np.sin(yaw), 0])
    up = np.cross(right, forward)
    return np.stack([right*np.cos(roll)+up*np.sin(roll),
                     right*np.sin(roll)-up*np.cos(roll), forward])


def project(xyz, info):
    x, y, z = (xyz @ camera(info["pose"]).T).T
    uv = np.stack([x, y], -1) * (info["pose"][3] / z[:, None])
    if "affine" in info:
        grid = np.asarray(info["affine"])
        return uv/10 @ grid[:2] + grid[2]
    return uv + [319.5, 239.5]


def sample_view(image, info, xyz):
    uv = project(xyz, info)
    height, width = image.shape[:2]
    # cv2.remap limits output dimensions to 32766. Sample in strips.
    rgb = np.concatenate([cv2.remap(image, block[:, None].astype("f"), None, cv2.INTER_LINEAR)[:, 0]
                          for block in np.array_split(uv, 1 + len(uv)//30000)])
    x, y = uv.T
    valid = (x > 35) & (x < width-40) & (y > 35) & (y < height-35)
    if "affine" in info:
        grid = np.asarray(info["affine"])
        units = (uv - grid[2]) @ np.linalg.inv(grid[:2])
        distance = abs(units - np.round(units))
        valid &= (distance.min(1) > .012) | (distance.max(1) > .115)
    else:
        valid &= (x-514)**2 + (y-222)**2 > 14**2
    valid &= (rgb.mean(1) > 42) & (rgb.mean(1) < 224)
    return uv, valid, rgb[:, ::-1]


def select(get, times, masks):
    """Latest eligible observation at GET, or zero for modern relief."""
    result = np.zeros(masks.shape[1], np.uint8)
    for i in np.argsort(times, kind="stable"):
        if times[i] <= get:
            result[masks[i]] = i+1
    return result


def field():
    xyz, nac, az, eye, obstruction = terrain()
    el = np.degrees(np.arctan2(xyz[..., 2], np.linalg.norm(xyz[..., :2], axis=2)))
    # Only the distant flank. Avoid assigning the lowest rays to a cropped DTM.
    keep = el >= 2.5
    seen = (visible(el) & (el > obstruction[:, None]))[keep]
    a, b = (v[keep] for v in np.gradient(xyz, axis=(0, 1)))
    normal = np.cross(a, b)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    tangent = a / np.linalg.norm(a, axis=1, keepdims=True)
    axes = np.stack([tangent, np.cross(normal, tangent), normal], 1)
    scale = np.column_stack([np.linalg.norm(a, axis=1)*.8, np.linalg.norm(b, axis=1)*.8,
                             np.full(len(a), .35)])
    # Deliberately cool false colour for relief. Light is illustrative.
    luma = np.clip(normal @ np.array([-.88, .22, .42]), 0, 1)
    base = (np.array([18, 30, 46]) + luma[:, None]*[109, 128, 144]).astype("u1")
    ridge = np.loadtxt(EVIDENCE / "ridge.tsv", skiprows=1, delimiter="\t")
    ref = np.interp(az, ridge[:, 0], ridge[:, 7])
    stats = dict(origin_lon_lat=OBSERVER, eye_m=eye, max_foreground_deg=obstruction.max(),
                 count=len(a), nac_count=int(nac[keep].sum()),
                 facing_count=int(seen.sum()), sector_deg=[22, 48], range_m=[12000, 27000],
                 vs_mons_profile_deg=np.percentile(abs(el.max(1)-ref), [50, 95, 100]).tolist())
    return xyz[keep], axes, scale, seen, base, nac[keep], stats


@njit
def composite(width, height, order, uv, cov, values):
    """Front-to-back alpha compositing in a three-sigma ellipse."""
    out = np.zeros((height, width, 4), np.float32)
    for k in order:
        u, v = uv[k]
        a, b, c = cov[k]
        dx, dy = 3*np.sqrt(a), 3*np.sqrt(c)
        det = a*c - b*b
        for j in range(max(0, int(np.ceil(v-dy))), min(height, int(v+dy)+1)):
            for i in range(max(0, int(np.ceil(u-dx))), min(width, int(u+dx)+1)):
                weight = 1-out[j, i, 3]
                if weight < .002:
                    continue
                x, y = i-u, j-v
                d = (c*x*x - 2*b*x*y + a*y*y) / det
                if d <= 9:
                    alpha = weight * .96 * np.exp(-.5*d)
                    out[j, i, 3] += alpha
                    for t in range(3):
                        out[j, i, t] += alpha * values[k, t]
    return out


def render(xyz, vectors, rgb, pose, size, origin=(0, 0, 0)):
    """Project the 3D covariance through the perspective Jacobian."""
    w, hgt = size
    rot = camera(pose)
    p = (xyz - origin) @ rot.T
    z = p[:, 2]
    if np.any(z <= 0):
        raise ValueError("Choose a camera outside this tile")
    q = p[:, :2] / z[:, None]
    uv = q*pose[3] + [(w-1)/2, (hgt-1)/2]
    d = vectors @ rot.T
    jac = (d[:, :, :2] - d[:, :, 2:] * q[:, None, :]) * (pose[3]/z)[:, None, None]
    c = jac.transpose(0, 2, 1) @ jac
    cov = np.column_stack([c[:, 0, 0]+.16, c[:, 0, 1], c[:, 1, 1]+.16])
    return composite(w, hgt, np.argsort(z), uv, cov, rgb)


def ply(path, xyz, axes, scale, rgb):
    """Binary degree-zero Gaussian PLY, right-handed local ENU in metres."""
    from scipy.spatial.transform import Rotation

    names = ["x", "y", "z", "nx", "ny", "nz", "f_dc_0", "f_dc_1", "f_dc_2", "opacity",
             "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3"]
    quat = Rotation.from_matrix(axes.transpose(0, 2, 1)).as_quat()[:, [3, 0, 1, 2]]
    header = ["ply", "format binary_little_endian 1.0", f"element vertex {len(xyz)}",
              *(f"property float {name}" for name in names), "end_header", ""]
    with path.open("wb") as f:
        f.write("\n".join(header).encode())
        np.column_stack([xyz, axes[:, 2], (rgb/255-.5)/.28209479177387814,
                         np.full(len(xyz), np.log(.96/.04)), np.log(scale), quat]).astype("<f4").tofile(f)


def tv_check(image, info, xyz, vectors, previous, ridge, earlier):
    """Compare rendered alpha and the original unsplatted profile with TV."""
    from station7 import angles

    view = render(xyz, vectors, previous, info["pose"], (640, 480))
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    smooth = cv2.medianBlur(gray, 7)
    observed = (smooth > 53).argmax(0)
    predicted = (view[:, :, 3] > .5).argmax(0)
    x = np.arange(640)
    az, _ = angles(info["pose"], x-319.5, 239.5-observed)
    use = (az > 22.5) & (az < 47.5) & (observed > 35) & (predicted > 35) & (x < 605) & (x > 35)
    profile = project(np.column_stack([
        np.sin(np.radians(ridge[:, 0])), np.cos(np.radians(ridge[:, 0])),
        np.tan(np.radians(ridge[:, 7]))]), info)
    ref = np.interp(x, profile[:, 0], profile[:, 1])
    lo, hi = [(smooth > threshold).argmax(0) for threshold in (43, 63)]
    # Independent of the model edge. Search the upper picture for a rising step.
    filtered = cv2.blur(gray.astype("f"), (9, 3))
    step = filtered[39:234] - filtered[31:226]
    gradient = step.argmax(0) + 35
    rows = np.column_stack([x, observed, predicted, ref, use.astype(int), lo, hi, gradient])

    def score(y, edge=observed):
        return np.percentile(abs(y[use]-edge[use]), [50, 95]).tolist()

    # Fixed low-pass luma agreement inside the flank. Exclude sky and tile edges.
    interior = cv2.erode(view[:, :, 3], np.ones((25, 25), "u1")) > .97
    interior &= (np.arange(480)[:, None] > observed + 12) & use
    actual = cv2.GaussianBlur(gray.astype("f"), (11, 11), 2)
    prior = cv2.GaussianBlur(cv2.cvtColor(view[:, :, :3], cv2.COLOR_RGB2GRAY), (11, 11), 2)
    # Matched rotation-only control, using the same earlier pictures and masks.
    y, x = np.indices(gray.shape)
    local = np.stack([x-319.5, y-239.5, np.full_like(x, info["pose"][3], dtype=float)], -1)
    rays = local.reshape(-1, 3) @ camera(info["pose"])
    flat = np.zeros((len(rays), 3), "u1")
    for source, obs in earlier:
        _, ok, value = sample_view(source, obs, rays)
        flat[ok] = value[ok]
    flat = flat.reshape(*gray.shape, 3)
    interior &= cv2.erode(flat.any(2).astype("u1"), np.ones((11, 11), "u1")) > 0
    fixed = cv2.GaussianBlur(cv2.cvtColor(flat.astype("f"), cv2.COLOR_RGB2GRAY), (11, 11), 2)
    return rows, dict(columns=int(use.sum()), rendered_px=score(predicted), profile_px=score(ref),
                      at_43_px=score(predicted, lo), at_63_px=score(predicted, hi),
                      gradient_px=score(predicted, gradient), interior_pixels=int(interior.sum()),
                      rotation_luma_r=float(np.corrcoef(actual[interior], fixed[interior])[0, 1]),
                      prior_luma_r=float(np.corrcoef(actual[interior], prior[interior])[0, 1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--cache", type=Path, default=RAW)
    parser.add_argument("--index", type=Path, default=ROOT.parent / "AiRT2/public/15/indexes/surfaceTv.json")
    parser.add_argument("--export", type=float, help="Export PLY and source lookup at GET seconds")
    args = parser.parse_args()
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    views = list(sources(args.cache, args.index))
    xyz, axes, scale, seen, base, nac, report = field()
    vectors = axes*scale[:, :, None]
    masks, colours = [], [base]
    times = [i["get"] for _, i in views]
    ridge = np.loadtxt(EVIDENCE / "ridge.tsv", skiprows=1, delimiter="\t")
    for im, info in views:
        _, mask, rgb = sample_view(im, info, xyz)
        masks.append(mask & seen)
        colours.append(rgb)
        info["accepted"] = int(masks[-1].sum())
    masks = np.stack(masks)
    colours = np.stack(colours)
    report["observations"] = [info for _, info in views]
    report["snapshots"] = []
    for k, get in enumerate([times[0]-1, *times]):
        if k and "pts" in views[k-1][1]:
            rows, stats = tv_check(*views[k-1], xyz, vectors, rgb, ridge, views[:k-1])
            report["observations"][k-1]["skyline"] = stats
            with (out / f"edge{k}.tsv").open("w", newline="\n") as f:
                np.savetxt(f, rows, fmt="%d\t%d\t%d\t%.4f\t%d\t%d\t%d\t%d", comments="",
                           header="x\tobserved_y\tsplat_y\tprofile_y\tused\ty43\ty63\tgradient")
        ids = select(get, times, masks)
        rgb = colours[ids, np.arange(len(ids))]
        report["snapshots"].append(dict(get=get, counts=np.bincount(ids, minlength=len(colours)).tolist()))
        view = render(xyz, vectors, rgb, [35, 6.1, 0, 1920], (960, 320))
        write_view(out / f"view{k}.png", view)
        if k in (0, 2, 4):
            view = render(xyz, vectors, rgb, [13, -15, 0, 1160], (960, 480), (8100, 3000, 6000))
            write_view(out / f"side{k}.png", view)
    (out / "result.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n",
                                    encoding="utf8", newline="\n")
    from proof_sheet import sheet
    sheet(out, times)
    if args.export is not None:
        ids = select(args.export, times, masks)
        stem = f"station7-{args.export}"
        ply(out / (stem+".ply"), xyz, axes, scale, colours[ids, np.arange(len(ids))])
        pixels = np.full((len(ids), 2), np.nan, "f")
        for i, (_, info) in enumerate(views, 1):
            pixels[ids == i] = project(xyz[ids == i], info)
        np.savez_compressed(out / (stem+".npz"), observation=ids, uv=pixels, nac=nac)
    print(json.dumps(report["snapshots"]))
    print([i.get("skyline") for _, i in views])


def write_view(path, view):
    rgb = np.clip(view[..., :3] + (1-view[..., 3:])*[5, 9, 16], 0, 255)
    if not cv2.imwrite(str(path), rgb[..., ::-1].astype("u1")):
        raise OSError(path)


if __name__ == "__main__":
    main()
