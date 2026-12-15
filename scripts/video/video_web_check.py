"""Decode each web file, check its clock and compare three pictures to the source."""

import json
from concurrent.futures import ThreadPoolExecutor

import av
import numpy as np
from PIL import Image
from video_dvd import LOCAL
from video_encode import FINISHED, frame_count, selections
from video_stage import checksum, verify

QC = LOCAL / "web-check"
FPS = 60000 / 1001


def compare(src, t, frame):
    # Seek the original independently. Compare both fields around the requested time.
    with av.open(str(src)) as movie:
        movie.seek(int(max(t - 0.10, 0) * av.time_base))
        fields = []
        for f in movie.decode(video=0):
            if f.time > t + 0.08:
                break
            if f.time >= t - 0.08:
                gray = f.to_ndarray(format="gray")[-frame.height :]
                fields.extend(gray[i::2] for i in (0, 1))
    pic = frame.to_ndarray(format="gray").astype(np.int16)
    return round(
        float(min(np.abs(x - pic[i::2]).mean() for x in fields for i in (0, 1))), 3
    )


def check(item):
    key, src, row = item
    path = FINISHED / "A15" / (key + ".mp4")
    report = QC / (key + ".json")
    digest = checksum(path)
    a, b = float(row["in_s"]), float(row["out_s"])
    if report.exists():
        old = json.loads(report.read_bytes())
        if (old["sha256"], old["source"], old["in_s"], old["out_s"]) == (
            digest,
            row["source"],
            a,
            b,
        ):
            return
    verify(path, b - a)
    expected = frame_count(row)
    pal = row["source"].startswith("BBC-")
    fps = 50 if pal else FPS
    samples = []
    sheet = Image.new("RGB", (960, 240))
    with av.open(str(path)) as movie:
        (v,) = movie.streams
        if (v.width, v.height, str(v.display_aspect_ratio), str(v.average_rate)) != (
            720,
            576 if pal else 480,
            "4/3",
            "50/1" if pal else "60000/1001",
        ):
            raise ValueError(key)
        v.thread_count = 4
        v.thread_type = "AUTO"
        v.codec_context.options = {"err_detect": "explode"}
        last_key = -1
        for n, f in enumerate(movie.decode(v)):
            if f.key_frame:
                last_key = n
            if (
                last_key < 0
                or n - last_key >= (50 if pal else 60)
                or f.is_corrupt
                or f.interlaced_frame
                or abs(f.time - n / fps) > 0.00001
            ):
                raise ValueError((key, n))
            if n in (0, expected // 2, expected - 1):
                sheet.paste(f.to_image().resize((320, 240)), (320 * len(samples), 0))
                samples.append(compare(src, a + n / fps, f))
    if n + 1 != expected:
        raise ValueError((key, n + 1, expected))
    sheet.save(QC / (key + ".jpg"), quality=92)
    result = {
        "id": key,
        "sha256": digest,
        "frames": expected,
        "bytes": path.stat().st_size,
        "mae": samples,
        "source": row["source"],
        "in_s": a,
        "out_s": b,
    }
    report.write_text(json.dumps(result) + "\n", encoding="utf8", newline="\n")
    print(key, samples, flush=True)


if __name__ == "__main__":
    QC.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(check, selections()))
