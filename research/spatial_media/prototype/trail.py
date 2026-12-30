"""Collect historical frames in order with hand-reviewed visibility windows."""
import cv2
import numpy as np
from motion import CACHE, FPS, START
from station7 import h

# Times in the full file, mask limits are horizontal fractions left and right.
# The crew cross the first sweep and reappear during the last zoom. Keep them
# in the moving video only. No background painting through unplaced footage.
SAMPLES = [
    (465.5,0,1),(467.5,0,.82),(469.5,0,.69),(473,0,.53),(478.5,0,.3),
    (481.5,.6,1),(485.5,.4,1),(488.5,.28,1),
    *((s,0,1) for s in [491.5,494.5,498,501.5,502.5,505.5,507,509.5,513.5,
                         515,518.5,522,525.5,527,528.5,530.5,532,533.5,536]),
    (539.5,0,.72),(541,0,.65),
    (584.5,0,.4),(586.5,0,.6),(588.5,0,.67),(590.5,0,.68),
    *((s,0,1) for s in [592.5,594.5,596,599.5,603,605,607.5,609,
                         613.5,619,624.5,628.5,631,634,663.5,667,673,676,681,684,686,688]),
    (690,.26,1),(692,.41,1)
]


def build():
    video = cv2.VideoCapture(str(CACHE/"station.mp4"))
    atlas = np.zeros((360*8, 480*8, 3), dtype=np.uint8)
    assert len(SAMPLES) <= 64
    observations = []
    for n, (s, left, right) in enumerate(SAMPLES):
        frame = round((s-START)*FPS)
        video.set(cv2.CAP_PROP_POS_FRAMES, frame)
        ok, image = video.read()
        if not ok or abs(video.get(cv2.CAP_PROP_POS_MSEC)-1000*frame/FPS) > 1:
            raise ValueError(s)
        i, j = divmod(n, 8)
        atlas[i*360:i*360+360, j*480:j*480+480] = cv2.resize(image, (480, 360), interpolation=cv2.INTER_AREA)
        observations.append([frame, left, right])
    video.release()
    cv2.imwrite(str(CACHE/"atlas.jpg"), atlas, [cv2.IMWRITE_JPEG_QUALITY, 91])
    cv2.imwrite(str(CACHE/"review.jpg"), cv2.resize(atlas, (1280, 960), interpolation=cv2.INTER_AREA))
    h.write_json(CACHE/"samples.json", observations)


if __name__ == "__main__":
    build()
