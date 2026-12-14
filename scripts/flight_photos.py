"""Export uncropped Flickr scans into the three Apollo flight photo folders.

uv run python scripts/flight_photos.py SOURCE EMPTY_OUTPUT > inventory.tsv
Use a local copy of the Flickr mission directory. Full resolution is native,
even for scans whose long edge differs from the historical folder name.
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

# The crescent occupies less than 1% of these four frames. The heavily
# tinted sky is brighter than the normal film base, even in the shadows.
CRESCENT_FRAMES = {"AS15-87-11722", "AS15-87-11723", "AS15-91-12404", "AS15-91-12405"}


def adjust(image, photo_id):
    # Estimate the film base from dark pixels, ignoring scan edges for metering.
    # Apply the transform to the complete image, including film markings.
    h, w = image.shape[:2]
    sample = image[h // 14 : -h // 14 : 10, w // 14 : -w // 14 : 10]
    gray = cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY)
    low, high = np.percentile(gray, [2, 99.5])
    dark = sample[gray <= min(low + 4, 67)]
    if len(dark) > gray.size * 0.003:
        base = np.median(dark, axis=0)
    else:
        base = np.full(3, 14.0)
    # Soft toe keeps detail in shadows. Fade channel offsets toward highlights.
    base = np.clip(base, 4, 68)
    lift = np.clip((206 - high) * 0.42, 0, 34)
    x = np.arange(256)
    curves = []
    for black in base:
        curves.append(
            np.interp(
                x,
                [0, black, black + 8, 120, 180, 220, 255],
                [0, 2, 7, 110 + lift, 184 + lift * 0.65, 229 + lift * 0.25, 255],
            )
        )
    lut = np.rint(np.array(curves).T).astype("uint8").reshape(256, 1, 3)
    # Give flat, evenly lit orbital scenes a little more tonal separation.
    mid = np.median(gray)
    extra = np.clip((100 - (high - low)) / 180, 0, 0.35) * np.clip(
        (mid - 70) / 30, 0, 1
    )
    taper = np.minimum(x, 255 - x) / 95
    offset = np.clip((x - mid) * extra, -15, 15) * np.minimum(taper, 1)
    lut = np.clip(np.rint(lut + offset[:, None, None]), 0, 255).astype("uint8")
    if photo_id in CRESCENT_FRAMES:
        sky = np.percentile(sample, 65, axis=(0, 1))
        curves = [
            np.interp(x, [0, b, b + 12, 235, 255], [0, 2, 8, 237, 255]) for b in sky
        ]
        lut = np.rint(np.array(curves).T).astype("uint8").reshape(256, 1, 3)
    out = cv2.LUT(image, lut)
    # Broad local contrast on luminance only, subdued at the extremes.
    small = cv2.resize(out, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    y = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
    detail = y - cv2.GaussianBlur(y, (0, 0), 7)
    weight = np.clip(np.minimum(y, 255 - y) / 55, 0, 1)
    delta = np.rint(np.clip(detail * 0.42, -13, 13) * weight + 128).astype("uint8")
    delta = cv2.resize(delta, (w, h))
    return cv2.addWeighted(out, 1, cv2.cvtColor(delta, cv2.COLOR_GRAY2BGR), 1, -128)


def export(src, dest):
    chart = src.stem.endswith("-chart")
    name = src.stem[:4].upper() + src.name[4:]
    image = cv2.imread(str(src))
    if image is None:
        raise ValueError(src)
    h, w = image.shape[:2]
    if not chart:
        image = adjust(image, src.stem)
    for folder, quality in [("4175", 92), ("1024", 86), ("100", 82)]:
        scale = 1 if folder == "4175" else int(folder) / max(h, w)
        size = round(w * scale), round(h * scale)
        frame = (
            image
            if scale == 1
            else cv2.resize(image, size, interpolation=cv2.INTER_AREA)
        )
        path = dest / folder / name
        if not cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, quality]):
            raise OSError(path)
    return f"{name[:-4]}\t{'chart' if chart else 'flight'}\t{src.name}\t{w}\t{h}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    files = sorted(args.source.glob("*.jpg"), key=lambda path: path.name)
    if not files:
        parser.error("No JPEG scans found")
    for folder in ("100", "1024", "4175"):
        (args.destination / folder).mkdir(parents=True)
    cv2.setNumThreads(1)
    sys.stdout.reconfigure(newline="\n")
    print("photo_id\tkind\tsource_file\twidth\theight")
    with ThreadPoolExecutor(8) as pool:
        for row in pool.map(lambda src: export(src, args.destination), files):
            print(row, flush=True)


if __name__ == "__main__":
    main()
