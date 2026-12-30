"""Estimate Falcon attitude using independent, skyline-calibrated landing-gear rays."""

from object_control import Photo, model, np, overlay, save
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

# Corners of the main struts (K), foot joints (F). Approximate GLB geometry
# measured in elevation from the centered model. P = partly hidden foot.
OBS = {
    11796: {
        "NK": (273, 239),
        "SK": (570, 264),
        "WK": (442, 212),
        "NP": (181, 360),
        "SF": (633, 402),
    },
    11839: {"SK": (148, 236), "EK": (536, 232), "SF": (31, 495), "EF": (636, 529)},
    11866: {
        "EK": (315, 318),
        "WK": (556, 315),
        "NK": (401, 303),
        "EP": (280, 423),
        "NP": (395, 410),
    },
    11818: {"EK": (441, 205), "NK": (647, 125), "EP": (401, 345), "NP": (711, 297)},
}
AXES = {"E": (1, 0, 0), "W": (-1, 0, 0), "S": (0, 0, 1), "N": (0, 0, -1)}


def gear(name):
    d, h = (2.95, 2.82) if name[1] == "K" else (4.18, 0.125)
    return np.array(AXES[name[0]]) * d + [0, h, 0]


def rot(a):
    return Rotation.from_euler("zxy", [a[0], a[1], -a[2]], degrees=True)


def solve():
    observations = list(OBS)
    fs = [Photo(k, 800) for k in observations]

    def residual(p, fixed=None):
        mount = rot(p[:3] if fixed is None else fixed)
        terms = []
        for i, (k, f) in enumerate(zip(observations, fs)):
            use = OBS[k]
            xyz = mount.apply(np.array([gear(u) for u in use]))
            xy = f.project(xyz - p[-12:].reshape(-1, 3)[i])
            delta = xy - np.array(list(use.values()))
            for tag, e in zip(use, delta):
                if tag[1] == "P":
                    continue
                terms.extend(e)
        return np.array(terms)

    init = np.r_[
        -6.9,
        8.6,
        0.0,
        -10.4,
        1.4,
        -0.8,
        4.8,
        1.4,
        8.8,
        -1.0,
        1.4,
        -21.8,
        4.3,
        1.4,
        -9.4,
    ]
    records = []
    for fixed in (None, [0, 0, 0], [-6.9, 8.6, 0]):
        result = least_squares(
            residual,
            init if fixed is None else init[3:],
            args=(fixed,),
            loss="soft_l1",
            f_scale=5,
        )
        error = float(np.sqrt(np.mean(result.fun**2)))
        attitude = result.x[:3] if fixed is None else np.array(fixed)
        records.append(
            {
                "zxy_deg": attitude.round(3).tolist(),
                "rms_px": round(error, 3),
                "centres": result.x[-12:].reshape(-1, 3).round(3).tolist(),
            }
        )
    # Refit attitude without each entire picture, then estimate only the
    # omitted camera translation using that attitude and score its gear.
    labels = np.array(
        [
            k
            for k, obs in OBS.items()
            for mark in obs
            if mark[1] != "P"
            for _ in range(2)
        ]
    )
    omitted = {}
    for i, key in enumerate(observations):
        test = labels == key
        refit = least_squares(
            lambda p, mask=~test: residual(p)[mask], init, loss="soft_l1", f_scale=5
        )
        fixed_pose = refit.x[:3].copy()

        def score(centre, pose=fixed_pose, ix=i, mask=test):
            translations = init[3:].copy()
            translations[3 * ix : 3 * (ix + 1)] = centre
            return residual(translations, pose)[mask]

        trial = least_squares(score, init[3 + 3 * i : 6 + 3 * i])
        omitted[key] = {
            "zxy_deg": fixed_pose.round(3).tolist(),
            "centre": trial.x.round(3).tolist(),
            "coordinate_rms_px": round(float(np.sqrt(np.mean(trial.fun**2))), 3),
        }
    print(omitted)
    orientation = rot(records[0]["zxy_deg"])
    controls = {
        k: orientation.apply(gear(k)) for k in [a + b for a in AXES for b in "KF"]
    }
    extra = {
        11928: {
            "SK": (394, 309),
            "NK": (494, 300),
            "SF": (382, 345),
            "NF": (523, 336),
            "EP": (425, 347),
        },
        11895: {
            "SK": (436, 358),
            "NK": (477, 355),
            "SF": (424, 378),
            "NF": (493, 375),
            "EP": (454, 378),
        },
        12447: {
            "EK": (358, 224),
            "WK": (591, 190),
            "NK": (435, 178),
            "EP": (329, 297),
            "NP": (425, 282),
        },
    }
    centres = records[0]["centres"].copy()
    for key, obs in extra.items():
        f = Photo(key, 800 if key == 12447 else 1000)
        fs.append(f)

        def error(p, f=f, obs=obs):
            return (
                f.project(np.stack([controls[k] for k in obs if k[1] != "P"]) - p)
                - np.array([x for k, x in obs.items() if k[1] != "P"])
            ).ravel()

        centre = least_squares(
            error,
            [75, 1.4, 6]
            if key == 11928
            else [127, 1.4, 30]
            if key == 11895
            else [2, 1.4, -26],
        ).x
        centres.append(centre.round(4).tolist())
    # Independent 3D flag controls from two different EVAs and one late
    # crossing. Validate the solution from near-orthogonal shots only.
    flag = {
        11866: [[233, 487], [266, 274]],
        11928: [[669, 341], [668, 307]],
        11895: [[563, 375], [563, 358]],
        12447: [[254, 342], [276, 154]],
    }
    cameras = {f.key: (f, np.array(c)) for f, c in zip(fs, centres)}
    for j, tag in enumerate(["base", "finial"]):

        def residual_flag(p, j=j):
            differences = []
            for key in (11866, 11928):
                f, c = cameras[key]
                differences.extend(f.project((p - c)[None])[0] - flag[key][j])
            return differences

        controls[tag] = least_squares(residual_flag, [0, 2 * j, -13]).x
    tiles = []
    verts, faces = model("falcon")
    rotated = orientation.apply(verts[:, [2, 1, 0]] * [-1, 1, 1])
    output = {}
    for f, centre in zip(fs, centres):
        pairs = []
        section = {}
        obs = {**OBS, **extra}[f.key].copy()
        if f.key in flag:
            obs.update(zip(["base", "finial"], flag[f.key]))
        for tag, xy in obs.items():
            is_flag = tag in ("base", "finial")
            check = (f.key not in (11866, 11928)) if is_flag else tag.endswith("P")
            pos = controls[tag.replace("P", "F")]
            projected = f.project((pos - centre)[None])[0]
            pairs.append((xy, projected, check))
            section[tag] = {
                "pick": xy,
                "delta_px": (projected - xy).round(2).tolist(),
                "check": check,
            }
        output[f.key] = {
            "centre": centre,
            "side": f.side,
            "train_attitude": f.key in OBS,
            "controls": section,
        }
        tiles.append(overlay(f, rotated - centre, faces, pairs))
    save(
        {
            "trials": records,
            "omitted": omitted,
            "landmarks_m": {k: p.round(3).tolist() for k, p in controls.items()},
            "photos": output,
        },
        "falcon",
        tiles,
        3,
    )
    print(records)
    for k, p in output.items():
        if k in flag:
            print(k, p["centre"], p["controls"]["base"], p["controls"]["finial"])
    print(controls)


if __name__ == "__main__":
    solve()
