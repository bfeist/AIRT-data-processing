"""Sensitivity to the partially occluded Station 7 ridge at 69/2821."""

import numpy as np
from reverse_sky import X, angles, grid, refit, sessions, table, views


def run():
    v = views(sessions[8], 8)
    p = np.stack([x[3] for x in v])
    e = np.stack([x[4] for x in v])
    j = next(j for j, x in enumerate(v) if x[1:3] == (69, 2821))
    rows = []
    for name in ("no2821", "flanks", "masked"):
        edge = e.copy()
        if name == "no2821":
            edge[j] = 0
        else:
            # Exclude the entire pair of suits at x ~138-205 in the 320 raster.
            edge[j, (X + 319 >= 2 * 124) & (X + 319 <= 2 * 218)] = 0
            if name == "flanks":
                edge = edge[j : j + 1]
        pose = p[j : j + 1] if name == "flanks" else p
        az, _ = angles(pose.T[:, :, None], X, 239 - edge)
        for delta, sky in grid(8):
            if not delta.any():
                first = sky
            q, r, train = refit(pose, edge, sky)
            test = (edge > 0) & ~train
            diff = np.interp(az, np.arange(1440) / 4, sky - first, period=360)
            fixed = np.radians(diff) * pose[:, 3, None]
            rows.append(
                [
                    name,
                    *delta,
                    test.sum(),
                    *np.round(
                        [
                            np.minimum(abs(r[test]), 12).mean(),
                            np.percentile(abs(fixed[edge > 0]), 95),
                            abs(q[:, 1] - pose[:, 1]).max(),
                        ],
                        5,
                    ),
                ]
            )
    table(
        "reverse_crest",
        "subset dx dz dh columns all_test_px fixed_p95_px max_pitch_change_deg",
        rows,
    )


if __name__ == "__main__":
    run()
