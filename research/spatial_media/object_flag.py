"""Test 11866 LM+wheel translations against the triangulated flag and TV."""

from object_control import CAT, cv2, json, np, save
from station7 import angles
from tv_scan import WORK

# Pole bottom and top inferred at 400x300 from the 160-wide cache, with
# provisional poses frozen from the original 50.7% edition, never refit here.
TV = {
    "d4t3c06a1-6000": [
        (29, [95.687, -4.233, 1.412, 879.42], [[30, 247], [49, 5]]),
        (44, [84.72, -4.423, 0.211, 880.576], [[140, 248], [156, 5]]),
        (58, [74.907, -4.478, -1.035, 883.487], [[239, 245], [258, 4]]),
    ],
    "d4t2c21a1-6000": [
        (970, [77.103, -4.022, 2.048, 881.611], [[186, 250], [200, 20]]),
        (1164, [91.535, 2.066, 3.436, 881.975], [[38, 314], [53, 80]]),
    ],
}


def check():
    falcon = json.loads((CAT / "object_falcon.json").read_bytes())
    rover = json.loads((CAT / "object_wheels.json").read_bytes())["sites"][
        "Falcon EVA3"
    ]
    lm = np.array(falcon["photos"]["11866"]["centre"])
    pivot = lm + np.array(rover["landmarks"]["GCTA"]) - rover["photo"]
    pole = np.array([falcon["landmarks_m"][k] for k in ("base", "finial")])
    records = []
    tiles = []
    for clip, items in TV.items():
        with np.load(WORK / (clip + ".npz")) as video:
            frames = video["frames"]
        for ix, p, xy in items:
            x, y = (np.array(xy) - [199.5, 149.5]).T * 1.6
            az, el = angles(p, x, -y)
            a, e = np.radians([az, el])
            rays = np.column_stack(
                (np.sin(a) * np.cos(e), np.sin(e), -np.cos(a) * np.cos(e))
            )
            ranges = np.linalg.lstsq(
                np.stack((-rays[0], rays[1]), axis=1), pole[1] - pole[0], rcond=None
            )[0]
            views = pole - rays * ranges[:, None]
            tv = views.mean(axis=0)

            def project(center, p=p):
                a, b, r = np.radians(p[:3])
                yaw = np.array([np.sin(a), 0, -np.cos(a)])
                right = np.array([np.cos(a), 0, np.sin(a)])
                up = np.array([0.0, 1.0, 0.0])
                normal = up * np.cos(b) - yaw * np.sin(b)
                xyz = (pole - center) @ np.array(
                    [
                        right * np.cos(r) + normal * np.sin(r),
                        right * np.sin(r) - normal * np.cos(r),
                        yaw * np.cos(b) + up * np.sin(b),
                    ]
                ).T
                return [199.5, 149.5] + p[3] / 1.6 * xyz[:, :2] / xyz[:, 2:]

            predictions = project(pivot)
            test = project(tv)
            records.append(
                {
                    "clip": clip,
                    "index": ix,
                    "pose": p,
                    "xy": xy,
                    "az_deg": az.round(2).tolist(),
                    "el_deg": el.round(2).tolist(),
                    "tv": tv.round(3).tolist(),
                    "residual_m": round(float(np.linalg.norm(views[1] - views[0])), 3),
                    "delta_px": (predictions - xy).round(2).tolist(),
                    "fit_px": (test - xy).round(2).tolist(),
                }
            )
            canvas = cv2.cvtColor(
                cv2.resize(frames[ix], (400, 300)), cv2.COLOR_GRAY2BGR
            )
            for observed, uv in zip(xy, predictions):
                cv2.circle(canvas, tuple(observed), 4, (0, 215, 255), 2)
                cv2.arrowedLine(
                    canvas, tuple(observed), tuple(np.int32(uv)), (30, 30, 255), 2
                )
            cv2.putText(
                canvas, clip[:7] + " " + str(ix), (15, 24), 0, 0.6, (255, 220, 80), 2
            )
            tiles.append(canvas)
    save({"pivot_11866": pivot.round(3).tolist(), "frames": records}, "flag", tiles, 3)
    print(pivot, records)


if __name__ == "__main__":
    check()
