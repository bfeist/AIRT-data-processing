"""Same-size cross-checks between fixed views. Offsets are 160-wide pixels."""

import hashlib
import json

import cv2
import numpy as np
from tv_scan import OUT, WORK


def main():
    held = json.loads((OUT / "tv_held.json").read_bytes())
    prior = np.fromfile(WORK / "D6T2C02A1.gray", np.uint8).reshape(-1, 120, 160)
    # Avoid most of the horizon, requiring structure in the central struts.
    refs = [
        np.median(prior[a:b], axis=0).astype("u1") for a, b in [(0, 10), (200, 240)]
    ]
    rows = []
    for item in held:
        path = WORK / (item["chapter"] + ".gray")
        images = np.memmap(path, dtype="u1", mode="r").reshape(-1, 120, 160)
        assert hashlib.sha256(images).hexdigest() == item["sha256"]
        evidence = []
        for image in images:
            results = []
            for ref in refs:
                _, peak, _, (ix, iy) = cv2.minMaxLoc(
                    cv2.matchTemplate(
                        image[45:116, 10:140], ref[54:110, 33:102], cv2.TM_CCOEFF_NORMED
                    )
                )
                dx, dy = ix - 23, iy - 9
                detail = cv2.matchTemplate(
                    image[80 + dy : 108 + dy, 38 + dx : 95 + dx],
                    ref[80:108, 38:95],
                    cv2.TM_CCOEFF_NORMED,
                )[0, 0]
                results.append([round(peak, 4), dx, dy, round(float(detail), 4)])
            evidence.append(results)
        values = np.array(evidence)
        passes = (
            (values[:, :, 0] >= 0.95)
            & (values[:, :, 3] >= 0.8)
            & (abs(values[:, :, 1:3]).max(2) <= 1)
        )
        runs = []
        for phase, ok in enumerate(passes.T):
            ix = np.flatnonzero(np.diff(np.r_[False, ok, False])).reshape(-1, 2)
            runs.extend([[phase, int(a), int(b)] for a, b in ix])
        print(item["chapter"], passes.sum(axis=0), runs[:8])
        rows.append({"chapter": item["chapter"], "runs": runs, "checks": evidence})
    (OUT / "tv_dvd_repeats.jsonl").write_bytes(
        b"".join((json.dumps(r, separators=(",", ":")) + "\n").encode() for r in rows)
    )


if __name__ == "__main__":
    main()
