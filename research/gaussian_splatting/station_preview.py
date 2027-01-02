"""Render a native FastGS inspection sheet from the archived station clouds."""
import cv2
import numpy as np

from fastgs_visit import draw
from fit_genesis import gpu, initialize
from station_visit import DEST, NAMES


def main():
    sheet = np.zeros((4*252, 3*360, 3), "u1")
    for i, key in enumerate(NAMES):
        with np.load(DEST/f"{key}.npz") as src:
            xyz = src["observations"][:, :3]
            rgb = src["rgb"]
            sigma = src["sigma"]
        raw = (DEST/f"{key}.ply").read_bytes().split(b"end_header\n", 1)[1]
        ply = np.frombuffer(raw, "<f4").reshape(-1, 17)
        assert np.isfinite(ply).all()
        np.testing.assert_array_equal(xyz, ply[:, :3])
        np.testing.assert_allclose(rgb, (ply[:, 6:9]*.28209479177387814+.5)*255, atol=.0001)
        model = initialize(np.ones_like(xyz), rgb)
        model[:2] = gpu(xyz), gpu(np.log(sigma.repeat(3, 1)))
        center = np.array([.035, .02, .04])
        forward = np.median(xyz[xyz[:, 2] > .1], axis=0)-center
        forward /= np.linalg.norm(forward)
        right = np.cross([0, 1, 0], forward)
        right /= np.linalg.norm(right)
        matrix = np.eye(4)
        matrix[:3, :3] = np.stack([right, np.cross(forward, right), forward])
        matrix[:3, 3] = -matrix[:3, :3] @ center
        pic = draw(model, (gpu(matrix), gpu(center), 720, 440, 630, 630, 360, 220))
        x, y = 360*(i%3), 252*(i//3)
        sheet[y:y+220, x:x+360] = cv2.resize(pic[..., ::-1], (360, 220), interpolation=3)
        cv2.putText(sheet, f"{key}   {NAMES[key]}", (x+8, y+241), 0, .5, (141, 200, 255), 1, cv2.LINE_AA)
    cv2.imwrite(str(DEST/"sites.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 95])


if __name__ == "__main__":
    main()
