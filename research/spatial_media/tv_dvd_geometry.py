"""Retrospective photo and pad tests for *held* final-park TV."""

import json
import struct

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from station7 import angles
from tv_dvd_clock import D, frames
from tv_fit import residual
from tv_scan import OUT, ROOT
from tv_sites import profile_at

APP = ROOT.parent / "AiRT2/public/15"
POS = np.array([127.349, 21.344])
BEARING = np.degrees(np.arctan2(-POS[0], POS[1])) % 360


def model():
    glb = (APP / "models/falcon.glb").read_bytes()
    n = struct.unpack_from("<I", glb, 12)[0]
    m = json.loads(glb[20 : 20 + n])
    q = np.frombuffer(
        glb, dtype="<f4", offset=n + 28, count=m["accessors"][0]["count"] * 3
    ).reshape(-1, 3)
    tri = np.frombuffer(
        glb,
        dtype="<u2",
        offset=n + 28 + m["bufferViews"][2]["byteOffset"],
        count=m["accessors"][2]["count"],
    ).reshape(-1, 3)
    return q, tri


def project(q, p):
    a, b, c = np.radians(p[:3])
    right = np.array([np.cos(a), 0, np.sin(a)])
    front = np.array([np.sin(a), 0, -np.cos(a)])
    up = np.array([0, 1, 0])
    x = q @ right
    y = q @ (np.cos(b) * up - np.sin(b) * front)
    z = q @ (np.cos(b) * front + np.sin(b) * up)
    return np.column_stack(
        [
            319.5 + p[3] * (np.cos(c) * x + np.sin(c) * y) / z,
            239.5 - p[3] * (np.cos(c) * y - np.sin(c) * x) / z,
        ]
    )


def transform(q, pitch=6.9, roll=8.6, yaw=0):
    return Rotation.from_euler("xzy", [roll, -pitch, yaw], degrees=True).apply(
        Rotation.from_euler("y", -90, degrees=True).apply(q)
    )


PADS = np.array([[4.23, 0, 0], [-4.23, 0, 0], [0, 0, -4.23]])


def ridge(image):
    x = np.r_[40:155, 420:590]
    y = 270 + np.diff(image[270:320, x].astype(float), axis=0).argmax(0) + 0.5
    return x - 319.5, 239.5 - y


# Pixel centres measured on source scans and the 640 x 480 median TV frame.
# Two outboard legs, near leg, white dome, dish tip, and the central bright
# leg attachment. The first three constrain scale. The upper three test it.
TV = np.array([[145, 411], [393, 399], [237, 430], [255, 223], [306, 235], [245, 352]])
PHOTOS = {
    "11895": np.array([1600, 1240])
    + [[170, 347], [470, 316], [294, 347], [286, 113], [352, 124], [287, 260]],
    "11925": np.array([2630, 1460])
    + [[150, 336], [452, 307], [275, 336], [267, 107], [334, 117], [272, 250]],
}


def transfer(image):
    sky = profile_at((*POS, 1.6))
    x, y = ridge(image)
    results = {}
    for row in json.loads((APP / "indexes/surfacePhotos.json").read_bytes()):
        key = row["id"][-5:]
        if key not in PHOTOS:
            continue
        _, tl, tr, _, bl = np.array(row["view"]["rays"])
        u, v = PHOTOS[key].T / 4175
        ray = tl + (tr - tl) * u[:, None] + (bl - tl) * v[:, None]
        a = np.degrees(np.arctan2(ray[:, 0], -ray[:, 2])) % 360
        e = np.degrees(np.arcsin(ray[:, 1] / np.linalg.norm(ray, axis=1)))

        def loss(params, a=a, e=e):
            p = params[:4]
            da, de = params[4:]
            az, el = angles(p, TV[:, 0] - 319.5, 239.5 - TV[:, 1])
            dxy = np.radians(np.stack([az - a - da, el - e - de], axis=1)) * p[3]
            r = residual(p, x, y, sky)
            return np.r_[
                r / np.sqrt(len(r) / 8),
                dxy[:3].ravel() / 4,
                (az[:2].mean() - BEARING) * 100,
            ]

        p = least_squares(loss, [280.5, 2, 0.5, 3800, 0, -0.1]).x
        da, de = p[4:]
        az, el = np.radians(a + da), np.radians(e + de)
        xyz = np.column_stack(
            [np.cos(el) * np.sin(az), np.sin(el), -np.cos(el) * np.cos(az)]
        )
        xy = project(xyz, p[:4])
        err = np.linalg.norm(xy - TV, axis=1)
        results[key] = {
            "photo_xy": PHOTOS[key].tolist(),
            "bearing_deg": a.round(4).tolist(),
            "elevation_deg": e.round(4).tolist(),
            "pose": p[:4].round(4).tolist(),
            "relative_angles_deg": p[4:].round(4).tolist(),
            "predicted_tv_xy": xy.round(2).tolist(),
            "distance_px": err.round(2).tolist(),
        }
    return results


def geometry(image, mode):
    sky = profile_at((*POS, 1.6))
    x, y = ridge(image)
    source = json.loads((OUT / "object_falcon.json").read_bytes())
    z, x_tilt, heading = source["trials"][0]["zxy_deg"]

    def rotate(q, yaw):
        if mode == "photo_attitude":
            return Rotation.from_euler(
                "zxy", [z, x_tilt, -heading], degrees=True
            ).apply(transform(q, 0, 0))
        if mode == "level":
            return transform(q, 0, 0)
        return transform(q, yaw=yaw)

    def predictions(params, q):
        p = params[:4]
        yaw, h = params[4:]
        return project(rotate(q, yaw) + [-POS[0], h, -POS[1]], p)

    def loss(params):
        p = params[:4]
        r = residual(p, x, y, sky)
        uv = predictions(params, PADS)
        return np.r_[r / np.sqrt(len(r) / 8), (uv - TV[:3]).ravel() / 4]

    start = np.array([280.5, 2.1, 0.5, 3650, -heading, -0.869])
    n = {"level": 0, "report": 5, "report_free_height": 6, "photo_attitude": 4}[mode]
    if n:

        def expand(p):
            return np.r_[p, start[n:]]

        params = expand(least_squares(lambda p: loss(expand(p)), start[:n]).x)
    else:
        prior = json.loads((OUT / "tv_liftoff.json").read_bytes())[0]
        params = np.r_[prior["pose"], 0, -0.869]
    q, t = model()
    xy = predictions(params, q)
    dist = predictions(params, PADS) - TV[:3]
    image_out = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    mask = np.zeros(image.shape, "u1")
    for r in xy[t].round().astype("i4"):
        cv2.fillConvexPoly(mask, r, 255)
    cv2.drawContours(
        image_out,
        cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)[0],
        -1,
        (255, 200, 40),
        1,
    )
    for u, v in zip(TV[:3], predictions(params, PADS).round().astype(int)):
        cv2.circle(image_out, u, 4, (30, 200, 255), 2)
        cv2.arrowedLine(image_out, u, v, (20, 50, 255), 2, tipLength=0.25)
    cv2.putText(
        image_out,
        mode,
        (18, 35),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.75,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    result = {
        "params": params.round(5).tolist(),
        "pad_errors_xy": dist.round(2).tolist(),
        "pad_rms_px": round(np.sqrt(np.mean(np.sum(dist**2, axis=1))), 2),
        "top_row_px": round(float(xy[:, 1].min()), 2),
        "ridge_median_p95_px": np.percentile(
            abs(residual(params[:4], x, y, sky)), [50, 95]
        )
        .round(3)
        .tolist(),
    }
    if mode == "photo_attitude":
        # Upper leg corners and flag measured by a separate photo fit.
        controls = source["landmarks_m"]
        for key, observed in [
            ("SK", [174, 350]),
            ("NK", [339, 333]),
            ("EK", [245, 352]),
            ("base", None),
            ("finial", None),
        ]:
            xyz = np.array([controls[key]]) + [-POS[0], params[5], -POS[1]]
            uv = project(xyz, params[:4])[0]
            result[key] = {"predicted": uv.round(2).tolist(), "observed": observed}
            if observed:
                result[key]["error_px"] = round(float(np.linalg.norm(uv - observed)), 2)
                cv2.circle(image_out, observed, 4, (40, 255, 50), 2)
                cv2.arrowedLine(
                    image_out,
                    observed,
                    uv.round().astype(int),
                    (40, 255, 50),
                    2,
                    tipLength=0.25,
                )
    return result, image_out


def main():
    D.mkdir(parents=True, exist_ok=True)
    image = np.median(frames("DVD")[:100], axis=0).astype("u1")
    results, images = {}, []
    for mode in ["level", "report", "report_free_height", "photo_attitude"]:
        results[mode], img = geometry(image, mode)
        images.append(img)
    results["observed_tv_xy"] = TV.tolist()
    results["photos"] = transfer(image)
    (OUT / "tv_dvd_geometry.json").write_bytes(
        (json.dumps(results, indent=2) + "\n").encode()
    )
    if not cv2.imwrite(
        str(OUT / "tv_dvd_geometry.png"),
        np.vstack([np.hstack(images[:2]), np.hstack(images[2:])]),
    ):
        raise OSError("Could not save overlay")


if __name__ == "__main__":
    main()
