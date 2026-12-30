"""Recover wheel, camera bracket and lander controls from calibrated film."""

import json
import struct

import cv2
import numpy as np
from object_survey import CAT, image, rows
from panorama import film, world
from station7 import ROOT

data = json.loads((CAT / "directions.json").read_bytes())


def model(name):
    raw = (ROOT.parent / f"AiRT2/public/15/models/{name}.glb").read_bytes()
    length = struct.unpack_from("<I", raw, 12)[0]
    glb = json.loads(raw[20 : 20 + length])

    def read(index):
        acc = glb["accessors"][index]
        view = glb["bufferViews"][acc["bufferView"]]
        offset = 28 + length + view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        return np.frombuffer(
            raw,
            {5126: "<f4", 5125: "<u4", 5123: "<u2"}[acc["componentType"]],
            count=acc["count"] * (3 if acc["type"] == "VEC3" else 1),
            offset=offset,
        ).reshape(-1, 3)

    p = glb["meshes"][0]["primitives"][0]
    return read(p["attributes"]["POSITION"]), read(p["indices"])


class Photo:
    def __init__(self, key, side=600):
        self.key = key
        name = rows[str(key)]["id"]
        self.pose = data["directions"][name]["pose"]
        self.grid = np.array(data["grids"][name]["affine"])
        self.side = side
        self.factor = 4000 / side
        ray = world(
            self.pose, np.array([[0.0, 0], [self.pose[3], 0], [0, self.pose[3]]])
        ) * [1, 1, -1]
        self.matrix = np.array(
            [ray[1] * np.sqrt(2) - ray[0], ray[2] * np.sqrt(2) - ray[0], ray[0]]
        ).T

    def rays(self, points):
        xy = film(self.grid, (np.atleast_2d(points) + 0.5) * self.factor - 0.5)
        return world(self.pose, xy) * [1, 1, -1]

    def project(self, dirs):
        v = dirs @ self.matrix
        xy = v[:, :2] * self.pose[3] / np.maximum(0.01, v[:, 2:])
        return (
            (xy / [10, -10]) @ self.grid[:2] + self.grid[2] + 0.5
        ) / self.factor - 0.5


def overlay(photo, verts, faces, pairs):
    """Contour from the projected GLB. Error vectors go from marks to model."""
    gray = cv2.resize(image(photo.key), (photo.side, photo.side))
    canvas = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    support = np.zeros_like(gray)
    for tri in np.int32(np.clip(photo.project(verts), -5000, 5000)[faces]):
        cv2.fillConvexPoly(support, tri, 255)
    edge = cv2.findContours(support, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    cv2.drawContours(canvas, edge, -1, (255, 230, 60), 1)
    for xy, uv, check in pairs:
        p, q = [tuple(np.rint(x).astype(int)) for x in (xy, uv)]
        cv2.circle(canvas, p, 6, (30, 180, 255) if check else (90, 255, 90), 2)
        cv2.arrowedLine(canvas, p, q, (45, 45, 255), 2, tipLength=0.4)
    cv2.putText(
        canvas,
        str(photo.key),
        (10, 24),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (70, 210, 255),
        2,
    )
    return cv2.resize(canvas, (500, 500), interpolation=cv2.INTER_AREA)


def save(records, name, tiles, cols):
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    canvas = np.vstack(
        [np.hstack(tiles[i : i + cols]) for i in range(0, len(tiles), cols)]
    )
    assert cv2.imwrite(str(CAT / f"object_{name}.jpg"), canvas)
    (CAT / f"object_{name}.json").write_text(
        json.dumps(records, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
        newline="\n",
    )
