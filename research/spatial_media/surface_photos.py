"""Build per-exposure Apollo 15 camera indicators for AiRT2 Lunar Surface."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

import numpy as np

from panorama import film, world
from exposure_catalog import catalog, EVIDENCE, ROOT, exposure_position, seconds


def field_of_view(measurements, frame):
    """Centre and four scan corners at unit optical depth. Renderer axes are E, U, S."""
    pose = measurements["directions"][frame]["pose"]
    affine = np.array(measurements["grids"][frame]["affine"])
    pixels = np.array([[0, 0], [3999, 0], [3999, 3999], [0, 3999]])
    xy = np.vstack(([0, 0], film(affine, pixels)))
    directions = world(pose, xy) * [1, 1, -1]
    rays = directions / (directions @ directions[0])[:, None]
    view = dict(bearing=pose[0], rays=rays.round(7).tolist())
    direction = measurements["directions"][frame]
    if direction.get("estimated"):
        view["approximate"] = True
    if direction.get("basis") == "helmet shadow":
        view["shadow"] = True
    return view


def build(indexes):
    placed, review, audit = catalog(indexes)
    poses = json.loads((EVIDENCE / "directions.json").read_bytes())
    for p in placed:
        if p["id"] in poses["directions"]:
            p["view"] = field_of_view(poses, p["id"])
    # The audit includes surface exposures with a disputed location, but
    # excludes orbital frames. Preserve their GET without inventing a pin.
    photos = placed + [
        dict(id=r["id"], eva=r["eva"], get=seconds(r["stamp"]),
             person=r["person"], mount=r["mount"])
        for r in audit if r["mount"] == "disputed"
    ]
    assert len(photos) == len(audit)
    return sorted(photos, key=lambda p: (p["get"], p["id"])), review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--indexes", type=Path, default=ROOT.parent / "AiRT2/public/15/indexes")
    parser.add_argument("--out", type=Path, default=ROOT / ".local/spatial/photos")
    args = parser.parse_args()
    photos, review = build(args.indexes)
    args.out.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(p, separators=(",", ":"), allow_nan=False) for p in photos]
    (args.out / "surfacePhotos.json").write_text("[\n"+",\n".join(lines)+"\n]\n", encoding="utf8", newline="\n")
    with (args.out / "unplaced.tsv").open("w", encoding="utf8", newline="") as f:
        tsv = csv.writer(f, delimiter="\t", lineterminator="\n")
        tsv.writerow(["id", "master_get", "app_time_id", "reason",
                      "earliest_get", "latest_get", "after_frame", "before_frame"])
        tsv.writerows(review)
    print(len(photos), "photos", sum("x" in p for p in photos), "positions",
          sum("view" in p for p in photos), "views")
    print(len(review), Counter(r[3] for r in review))


if __name__ == "__main__":
    main()
