"""Survey rover/LM visibility and preserve evidence for photogrammetry."""

import csv
import sys
from pathlib import Path

import cv2
import numpy as np
from scan_survey import CACHE

OUT = CACHE.parent / "objects"
OUT.mkdir(exist_ok=True)
CAT = Path(__file__).resolve().parents[2] / "MISSION_DATA/15/catalog/spatial_media"
rows = {
    r["id"].split("-")[-1]: r
    for r in csv.DictReader((CAT / "exposures.tsv").open(), delimiter="\t")
}


def image(key):
    with np.load(CACHE / (rows[str(key)]["id"] + ".npz")) as source:
        if source["sha"].item() != rows[str(key)]["sha256"]:
            raise ValueError(f"Wrong cached scan {key}")
        return source["image"]


def sheet(keys, name, size=128, cols=10):
    canvas = np.zeros(
        ((len(keys) + cols - 1) // cols * (size + 17), cols * size), np.uint8
    )
    for i, key in enumerate(keys):
        y, x = i // cols * (size + 17), i % cols * size
        canvas[y : y + size, x : x + size] = cv2.resize(
            image(key), (size, size), interpolation=cv2.INTER_AREA
        )
        cv2.putText(
            canvas, key, (x + 2, y + size + 13), cv2.FONT_HERSHEY_SIMPLEX, 0.46, 235
        )
    cv2.imwrite(str(OUT / (name + ".jpg")), canvas, [cv2.IMWRITE_JPEG_QUALITY, 94])


def expand(s):
    result = set()
    for item in s.split():
        a, *b = item.split("-")
        result.update(str(i) for i in range(int(a), int(b[0] if b else a) + 1))
    assert not (result - set(rows))
    return result


# Candidate list from inspection of 128-pixel sheets followed by focused
# checks and caption review. An edge, shadow or partial fitting can qualify.
LRV = expand(
    "11060-11063 11065 11090-11092 11108 11119-11122 11129 11135 11167-11170 11191 11192 11194-11203 11411-11414 11416 11422 11423 11436-11438 11449-11452 11470-11473 11478-11480 11490-11495 11587 11598 11599 11601-11603 11618 11658-11661 11780 11785-11787 11805 11806 11821 11822 11852 11853 11861 11862 11864-11866 11874 11875 11891 11892 11899-11903 12179 12214-12220 12231 12410 12411 12432-12438 12446 12447"
)
LM = expand(
    "11056 11057 11192-11195 11323-11325 11353-11364 11366 11367 11376 11379-11388 11390-11397 11598-11602 11730-11744 11751 11754-11758 11795-11797 11817-11819 11822 11838-11842 11852 11853 11863-11866 11882-11886 11895-11897 11925 11928 11930-11954 12429 12430 12444-12451"
)
WEAK = expand(
    "11192-11195 11323-11325 11366 11367 11376 11416 11785-11787 11805 11806 11821 11822 11931-11954 12410 12411 12438"
)


def inventory():
    from object_falcon import OBS
    from object_wheels import CHECKS, HEADS, PICKS

    hubs = {str(k) for _, _, p in PICKS.values() for k, n, g in p}
    tests = {str(k) for p in CHECKS.values() for k, n, g, x, y in p}
    heads = {str(k): desc for k, n, x, y, desc in HEADS}
    gear = {str(k) for k in [*OBS, 11928, 11895, 12447]}
    with (CAT / "object_survey.tsv").open("w", encoding="utf8", newline="") as file:
        w = csv.writer(file, delimiter="\t", lineterminator="\n")
        w.writerow(["id", "get", "sheet", "cell", "LRV", "LM", "head", "pointing"])
        for i, (k, r) in enumerate(rows.items()):
            label = "weak" if k in WEAK else "candidate"
            lrv = (
                "wheel fit"
                if k in hubs
                else "wheel check"
                if k in tests
                else label
                if k in LRV
                else "-"
            )
            lm = "gear" if k in gear else label if k in LM else "-"
            w.writerow(
                [
                    r["id"],
                    r["get"],
                    i // 100,
                    i % 100,
                    lrv,
                    lm,
                    heads.get(k, "-"),
                    r["pointing"],
                ]
            )
    print(len(LRV), len(LM), len(heads), len(hubs), len(tests))


if __name__ == "__main__":
    if sys.argv[1:] == ["--inventory"]:
        inventory()
    elif len(sys.argv) > 1:
        sheet(sys.argv[3:], "detail", int(sys.argv[1]), int(sys.argv[2]))
    else:
        for i in range(0, len(rows), 100):
            sheet(list(rows)[i : i + 100], f"scans{i // 100}")
