"""Checks on independent objects, pose ambiguity, motion and scale."""

from itertools import product

import cv2
import numpy as np
from reverse_people import (
    OUT,
    D,
    body,
    get,
    ground,
    mapping,
    marks,
    photos,
    pivot,
    pixel,
    poses,
    ray,
    table,
    track,
)
from reverse_photo import (
    Photo,
    basis,
    gear_camera,
    gear_tv,
    image,
    point,
    shots,
    wheels,
)


def alsep(west=False):
    # LROC 2016 table, Central Station and candidate PSE. Pixel picks at base.
    xz = (
        np.array([[3.62991, 26.13406], [3.62980, 26.13411]]) - mapping["originLonLat"]
    ) * mapping["metresPerDegreeXZ"]
    if west:
        xz[1] = xz[0] - [2.7, 0]
    xyz = np.column_stack([xz[:, 0], ground(*xz.T), xz[:, 1]])
    rows, images = [], []
    for i, k, obs in [
        (44, 170, [(198, 190), (43, 187)]),
        (44, 220, [(249, 195), (74, 190)]),
        (48, 520, [(303, 230), (129, 228)]),
        (48, 540, [(256, 228), (95, 226)]),
        (12420, 0, [(920, 544), (769, 534)]),
        (12421, 0, [(199, 494), (41, 484)]),
        (11064, 0, [(860, 704), (738, 697)]),
    ]:
        if k:
            base = pivot(i)
            p = poses(i)[k]
            rays = np.array([ray(p, *a) for a in obs])
            screen = np.array([pixel(t - base, p) for t in xyz])
            frame = np.load(D / f"{i}.npy", "r")[k]
            crop = [0, 0]
        else:
            f = Photo(i, 1440)
            r = photos[str(i)]
            base = np.array([r["x"], ground(r["x"], r["z"]) + 1.4, r["z"]])
            rays = f.rays(obs)
            screen = f.project(xyz - base)
            x, y = obs[0]
            crop = [max(0, x - 230), y - 145]
            frame = cv2.resize(image(i), (1440, 1440))[
                y - 145 : y + 95, crop[0] : crop[0] + 320
            ]
        im = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        for a, b in zip(obs, screen, strict=True):
            cv2.circle(im, point(np.array(a) - crop), 5, (0, 255, 0), 2)
            cv2.arrowedLine(
                im, point(np.array(a) - crop), point(b - crop), (0, 140, 255), 2
            )
        cv2.putText(im, f"{i}/{k}", (6, 26), 0, 0.65, (255, 255, 255))
        images.append(im)
        rays /= np.linalg.norm(rays[:, [0, 2]], axis=1)[:, None]
        az = np.degrees(np.arctan2(rays[:, 0], -rays[:, 2])) % 360

        def fix(a, b):
            M = np.stack([a[[0, 2]], -b[[0, 2]]], axis=1)
            z = np.linalg.solve(M, xz[0] - xz[1])
            points = xyz - z[:, None] * [a, b]
            return points.mean(0), points[0, 1] - points[1, 1], min(z)

        q, dy, d = fix(*rays)
        spread = []
        for u, v in product([-0.5, 0.5], repeat=2):
            t = np.radians(az + [u, v])
            a, b = np.column_stack([np.sin(t), rays[:, 1], -np.cos(t)])
            alt, _, near = fix(a, b)
            if near > 0:
                spread.append(np.linalg.norm((q - alt)[[0, 2]]))
        rows.append(
            [
                i,
                k,
                *np.ravel(obs),
                *np.round(
                    [
                        *az,
                        *base,
                        *q,
                        np.linalg.norm((q - base)[[0, 2]]),
                        q[1] - base[1],
                        dy,
                        d,
                        max(spread, default=-1),
                        *np.linalg.norm(screen - obs, axis=1),
                    ],
                    3,
                ),
            ]
        )
    table(
        "reverse_west" if west else "reverse_alsep",
        "id sample central_u central_v pse_u pse_v central_az pse_az old_x old_y old_z x y z plan dy vertical_misclosure min_depth stress_m central_px pse_px",
        rows,
    )
    if west:
        return
    images.append(images[0] * 0)
    cv2.imwrite(
        str(OUT / "reverse_alsep.jpg"),
        np.vstack([np.hstack(images[i : i + 2]) for i in range(0, 8, 2)]),
    )


def checks():
    rows = []
    o = gear_camera()
    w = wheels["sites"]["Falcon EVA3"]
    for method, camera in [
        ("gear", o),
        ("flag", pivot(92) - [0, ground(0, 0), 0]),
        ("alt", np.array(gear_tv["independent_strut_trials"][2][4:])),
    ]:
        axle = camera - np.array(wheels["camera"]["point"]) @ basis(
            *w["heading_pitch_roll"]
        )
        base = np.array([-6.679, ground(-6.679, -8.422) - ground(0, 0) + 0.39, -8.422])
        terrain = ground(axle[0], axle[2]) - ground(0, 0) + 0.39
        rows.append(
            [
                method,
                *np.round(
                    [
                        *base,
                        *axle,
                        np.linalg.norm((axle - base)[[0, 2]]),
                        axle[1] - base[1],
                        axle[1] - terrain,
                    ],
                    4,
                ),
            ]
        )
    table(
        "reverse_rover",
        "pivot old_x old_y old_z x y z delta_plan dy axle_height_error",
        rows,
    )
    # Forward prediction from the central 11062 body measurement on either side.
    w = wheels["sites"]["8 EVA3"]
    o = np.array([-68.324, 0.39, -41.748]) + np.array(
        wheels["camera"]["omitted"]["11062"]
    ) @ basis(*w["heading_pitch_roll"])
    _, i, k, boots, chest, _ = shots[-1]
    p = poses(i)[k]
    d = np.linalg.norm(body(p, *boots)[[0, 2]])
    r = photos["11062"]
    base = np.array(
        [r["x"], ground(r["x"], r["z"]) - ground(-68.324, -41.748) + 1.4, r["z"]]
    )
    test = []
    for name, c in [
        ("old", base),
        ("TV", o + (d - 0.25) * ray(p, *chest)),
        ("film", np.array(w["photo"])),
    ]:
        for key, tag in [(11061, "BR"), (11063, "FR"), (11063, "GCTA")]:
            q = w["measurements"][str(key)][tag]
            pt = o if tag == "GCTA" else w["landmarks"][tag]
            err = Photo(key, 600).project(np.array([pt - c]))[0] - q["observed"]
            test.append([key, tag, name, *np.round([*err, np.linalg.norm(err)], 3)])
    table("reverse_neighbors", "photo mark method dx dy error", test)


def motion():
    rows = []
    for i, person, start, end in [
        (30, "Irwin", 408, 490),
        (71, "Irwin", 1075, 1110),
        (92, "Scott", 305, 346),
        (95, "Irwin", 525, 666),
    ]:
        obs = [
            (k, x, y, t)
            for j, k, n, x, y, t, _ in marks
            if j == i and n == person and start <= k <= end
        ]
        ref = np.stack([track(person, get(i, k)) for k, *_ in obs])
        vec = np.stack([body(poses(i)[k], x, y, t) for k, x, y, t in obs])
        u = np.array([k for k, *_ in obs])
        # Fit even observations only. Predict the remaining boot and suit-top rows.
        design = (
            np.column_stack([np.ones_like(u), u - u[0]])
            if i == 71
            else np.ones((len(u), 1))
        )
        fit = design @ np.linalg.lstsq(design[::2], vec[::2], rcond=None)[0]
        for j, (k, x, y, t) in enumerate(obs):
            p = poses(i)[k]

            def error(q, p=p, x=x, y=y, t=t):
                a = pixel(q, p)
                b = pixel(q + [0, 1.85, 0], p)
                return [np.linalg.norm(a - [x, y]), abs(b[1] - t)]

            rows.append(
                [
                    i,
                    k,
                    int(j % 2),
                    *np.round(
                        [
                            get(i, k),
                            *(fit[j] + pivot(i)),
                            *error(ref[j] - pivot(i)),
                            *error(fit[j]),
                            *vec[j],
                        ],
                        4,
                    ),
                ]
            )
    table(
        "reverse_motion",
        "cut sample reserved get x y z old_boot_px old_top_px boot_px top_px measured_dx measured_dy measured_dz",
        rows,
    )
    # Follow the bright top of the foreground pack, never use the foot for tracking.
    frames = np.load(D / "71.npy", "r")
    rows = []
    last = 280
    for k in range(1075, 1111):
        im = frames[k]
        y, x = np.where(
            (im > 155)
            & (np.abs(np.arange(320) - last) < 42)
            & (np.arange(240)[:, None] > 35)
        )
        if len(y) < 15:
            raise ValueError(k)
        top = np.percentile(y, 2)
        last = np.median(x[y < top + 15])
        v = ray(poses(71)[k], last, top)
        rows.append(
            [
                k,
                *np.round(
                    [
                        get(71, k),
                        last,
                        top,
                        np.degrees(np.arctan2(v[0], -v[2])) % 360,
                        np.degrees(np.arctan(v[1])),
                    ],
                    4,
                ),
            ]
        )
    table("reverse_cap", "sample get x top bearing elevation", rows)


def shadows():
    # Approximate solar altitude and azimuth in the ALSJ Scotti table.
    rows = []
    for i, k, x, y, top, tip, el, az in [
        (35, 540, 274, 198, 80, (41, 177), 21, 101),
        (92, 290, 144, 163, 72, (32, 173), 38, 112),
        (92, 332, 111, 159, 80, (20, 166), 38, 112),
    ]:
        p = poses(i)[k]
        v = body(p, x, y, top)
        for slope in [-5, 0, 5]:
            length = 1.85 / (np.tan(np.radians(el)) + np.tan(np.radians(slope)))
            foot = ray(p, x, y)
            shift = length * np.array(
                [
                    -np.sin(np.radians(az)),
                    np.tan(np.radians(slope)),
                    np.cos(np.radians(az)),
                ]
            )
            d = np.linalg.lstsq(
                np.stack([ray(p, *tip), -foot], axis=1), shift, rcond=None
            )[0]
            xy = pixel(v + shift, p)
            rows.append(
                [
                    i,
                    k,
                    *tip,
                    slope,
                    *np.round([length, d[1], *xy, np.linalg.norm(xy - tip)], 3),
                ]
            )
    table(
        "reverse_shadow",
        "cut sample u v slope length implied_range predicted_x predicted_y error_px",
        rows,
    )


if __name__ == "__main__":
    alsep()
    alsep(True)
    checks()
    motion()
    shadows()
