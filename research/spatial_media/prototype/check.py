"""Compare off-ridge TV patches on opposite sweeps using the exported track."""
import base64
import shutil
import subprocess

import cv2
import numpy as np

from motion import CACHE, COUNT, FPS, START, STRIDE
from station7 import angles, h
from build import HERE, audio_window


def project(az, el, pose):
    """Convert east-positive bearings to display pixels in the return view."""
    yaw, pitch, roll = np.radians(pose[:3])
    d, alt = np.radians(az)-yaw, np.radians(el)
    x = np.sin(d)*np.cos(alt)
    z = np.cos(d)*np.cos(alt)
    y = np.sin(alt)*np.cos(pitch)-z*np.sin(pitch)
    scale = pose[3]/(z*np.cos(pitch)+np.sin(alt)*np.sin(pitch))
    return (319.5+(x*np.cos(roll)+y*np.sin(roll))*scale,
            239.5+(x*np.sin(roll)-y*np.cos(roll))*scale)


def compare(a, b, pose_a, pose_b):
    # Sample 41x41 patches well below the sky, with 15 pixels of search
    # margin on the return. Ignore blank patches and demand a distinct peak.
    v, u = np.mgrid[:480, :640]
    x, y = project(*angles(pose_a, u-319.5, 239.5-v), pose_b)
    warped = cv2.remap(b, x.astype("f"), y.astype("f"), cv2.INTER_LINEAR)
    errors = []
    for j in (300, 350, 400):
        for i in range(80, 581, 50):
            box = np.s_[j-35:j+36, i-35:i+36]
            if x[box].min() < 25 or x[box].max() > 606 or y[box].min() < 20 or y[box].max() > 450:
                continue
            target = a[j-20:j+21, i-20:i+21]
            if target.std() < 3:
                continue
            score = cv2.matchTemplate(warped[box], target, cv2.TM_CCOEFF_NORMED)
            _, peak, _, (m, n) = cv2.minMaxLoc(score)
            score[max(0, n-5):n+6, max(0, m-5):m+6] = -1
            if peak >= .6 and peak-score.max() >= .06:
                errors.append((m-15, n-15))
    return errors


def check_audio():
    """Check the actual packaged stream against the 8 kHz SG playback schedule."""
    source, _, offset, rate = audio_window()
    packed = CACHE / "station-sound.mp4"
    html = (HERE / "Station-7.html").read_bytes()
    assert base64.b64decode(html.split(b'video:"', 1)[1].split(b'"', 1)[0]) == packed.read_bytes()

    def decode(path, limit, skip=0):
        data = subprocess.check_output([
            shutil.which("ffmpeg") or "ffmpeg", "-v", "error", "-nostdin", "-i", str(path),
            "-vn", "-ss", str(skip), "-t", str(limit), "-ar", "48000", "-ac", "1", "-f", "f32le", "-"
        ], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return np.frombuffer(data, dtype="<f4")

    skip = int(offset)-1
    ref = decode(CACHE / source.name, COUNT/FPS/rate+3, skip)
    offset -= skip
    actual = decode(packed, COUNT/FPS)
    assert abs(len(actual)-round(COUNT/FPS*48000)) <= 1
    for second in (0.2, 65, 142, 222, 284):
        i = round(second*48000)
        target = actual[i:i+24000]
        positions = offset*48000 + np.arange(i-4800, i+28800)/rate
        start = int(positions[0])
        window = ref[start:start+34000]
        expected = np.interp(positions-start, np.arange(len(window)), window).astype("f")
        score = cv2.matchTemplate(expected[:, None], target[:, None], cv2.TM_CCOEFF_NORMED)
        lag = (score.argmax()-4800)/48
        print(f"{second} s, SG match {score.max():.3f}, lag {lag:.3f} ms")
        assert abs(lag) <= 2 and score.max() > .85


def run():
    check_audio()
    track = np.array(h.read(CACHE/"track.json"))
    assert len(track) == 1+(COUNT-1)//STRIDE
    frames = h.read(CACHE/"samples.json")
    ids = [i for i, _, _ in frames]
    assert ids == sorted(set(ids)) and ids[-1] < COUNT
    assert all(0 <= left < right <= 1 and track[round(i/STRIDE), 4] for i, left, right in frames)
    video = cv2.VideoCapture(str(CACHE/"station.mp4"))
    assert int(video.get(cv2.CAP_PROP_FRAME_COUNT)) == COUNT

    def frame(second):
        k = round((second-START)*FPS/STRIDE)
        video.set(cv2.CAP_PROP_POS_FRAMES, k*STRIDE)
        ok, img = video.read()
        assert ok and abs(video.get(cv2.CAP_PROP_POS_MSEC)-1000*k*STRIDE/FPS) < 1
        return cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (5, 5), 1), track[k]

    measures = []
    for a, b in [(498,613.5), (507,607.5), (513.5,605), (518.5,599.5),
                 (522,599.5), (527,596), (530,595), (533.5,590.5), (536,588.5)]:
        first, pa = frame(a)
        second, pb = frame(b)
        offsets = compare(first, second, pa, pb)
        measures.extend(offsets)
        print(a, b, len(offsets), "matches", offsets)
    video.release()
    if measures:
        print(len(measures), "patches, median and p95", np.percentile(np.linalg.norm(measures, axis=1), [50,95]))


if __name__ == "__main__":
    run()
