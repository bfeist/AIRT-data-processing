"""Locate original transmissions inside PAO replay windows against delivered CAPCOM."""

import csv
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from tail105 import delivery
from scipy import fft, ndimage

HERE = Path(__file__).resolve().parents[2]
CACHE = HERE / ".local/airt15/sg"
FINAL = Path("D:/Apollo_15_30-Track/final")
RANGES = HERE.parent / "AiRT2/public/15/MOCRviz/data/tape_ranges.csv"
DRIFT = HERE / "MISSION_DATA/15/catalog/sg_drift/sg_drift_maps.json"
# Original IA seconds covering replay and surrounding announcement, and search GET hours.
WINDOWS = [
    (542, 1479, 1660, 7.3, 8.2),
    (546, 4690, 4779, 31.6, 32.4),
    (551, 2700, 2935, 55.7, 56.4),
    (553, 7153, 7340, 70.8, 71.4),
    (558, 2606, 2906, 96.65, 97.25),
    (561, 1284, 1845, 107.45, 108.25),
    (561, 7655, 7697, 109.7, 110.1),
    (561, 8030, 8268, 110, 112.6),
    (566, 6734, 6900, 129.5, 130.5),
    (574, 1269, 1500, 149.58, 149.95),
    (574, 2103, 2210, 150, 150.65),
    (579, 3331, 3782, 168.9, 170.2),
    (582, 5404, 7177, 192.65, 193.65),
    (586, 4742, 5034, 217.5, 219.1),
]


def output_time(reel, t):
    return t + sum(
        c * (t / reel["drift_scale_s"]) ** i
        for i, c in enumerate(reel["drift_coefficients_s"], 1)
    )


def capcom(start, end, channel):
    with (FINAL / "tape_channel_key.tsv").open(encoding="utf-8-sig") as f:
        paths = {
            r["tape"][4:]: FINAL / r["final_wav"]
            for r in csv.DictReader(f, delimiter="\t")
            if r["mapped_track"] == f"CH{channel}" and r["head"].startswith("HR1")
        }
    out = np.zeros((end - start) * 8000, np.float32)
    for line in reversed(RANGES.read_text().splitlines()):
        tape, _, _, _, ch, a, b, offset = line.split("|")
        if int(ch) != channel:
            continue
        lo, hi = max(start, float(a)), min(end, float(b))
        if hi <= lo:
            continue
        i, j = round((lo - start) * 8000), round((hi - start) * 8000)
        x, rate = sf.read(
            delivery(paths[tape]),
            start=round((lo - float(a) + float(offset)) * 8000),
            frames=j - i,
            dtype="float32",
        )
        assert rate == 8000
        out[i : i + len(x)] = x
    return out


def features(x):
    # 25 ms hop. Suppress stationary line noise and gain differences.
    frames = np.lib.stride_tricks.sliding_window_view(x, 400)[::200]
    power = np.abs(fft.rfft(frames * np.hanning(400).astype("f"))) ** 2
    bands = np.add.reduceat(
        power[:, :145], [12, 19, 26, 34, 44, 55, 68, 83, 100, 120], axis=1
    )
    y = np.log(np.maximum(bands.T, 1e-10))
    return np.clip(y - ndimage.uniform_filter1d(y, 35, axis=1), -2.5, 3)


def match(x, y, step=4):
    width = 8 * 40
    n = fft.next_fast_len(y.shape[1] + width)
    ref = fft.rfft(y, n)
    energy = np.r_[0, np.cumsum((y**2).sum(axis=0), dtype=float)]
    norm = np.sqrt(np.maximum(energy[width:] - energy[:-width], 1e-6))
    for i in range(0, x.shape[1] - width, step * 40):
        q = x[:, i : i + width]
        cc = fft.irfft((fft.rfft(q[:, ::-1], n) * ref).sum(axis=0), n)[
            width - 1 : y.shape[1]
        ]
        cc /= norm * max(float(np.sqrt((q**2).sum())), 1e-6)
        j = cc.argmax()
        value = cc[j]
        cc[max(0, j - 80) : j + 81] = 0
        if value > 0.25 and value > cc.max() + 0.075:
            yield i / 40, j / 40, value


def scan(number, start, end, lo, hi, reel):
    pcm = CACHE / f"{number}-AAA.s16"
    left, right = [round(output_time(reel, t) * 8000) for t in (start, end)]
    x = features(np.memmap(pcm, dtype="<i2", mode="r")[left:right].astype("f") / 32768)
    for channel in (15, 14):
        audio = capcom(round(lo * 3600), round(hi * 3600), channel)
        if not audio.any():
            continue
        for i, j, score in match(x, features(audio)):
            t = left / 8000 + i
            g = round(lo * 3600) + j
            yield f"{number}\t{channel}\t{t:.3f}\t{g:.3f}\t{g - t:.3f}\t{score:.3f}"


def propose(path):
    """Collapse repeated spectral matches, keeping one copy of each source interval."""
    data = np.loadtxt(path, ndmin=2)
    if not data.size:
        return
    best = [
        max(data[data[:, 2] == t], key=lambda r: r[5]) for t in sorted(set(data[:, 2]))
    ]
    groups = []
    for row in best:
        if row[5] < 0.38:
            continue
        if (
            groups
            and row[2] - groups[-1][-1][2] <= 16
            and abs(row[4] - groups[-1][-1][4]) <= 0.45
        ):
            groups[-1].append(row)
        else:
            groups.append([row])
    clips = []
    for rows in groups:
        z = np.array(rows)
        if len(rows) < 2 or z[:, 5].max() < 0.48:
            continue
        a, b, delta = z[0, 2] - 1, z[-1, 2] + 9, np.median(z[:, 4])
        if clips:
            prev = clips[-1]
            if a < prev[1]:
                a = prev[1] = (a + prev[1]) / 2
            a = max(a, prev[1] + prev[2] - delta)
        if b - a >= 4:
            clips.append([a, b, delta, len(rows), z[:, 5].max()])
    for a, b, delta, count, score in clips:
        yield f"{int(data[0, 0])}\t{a:.3f}\t{b:.3f}\t{a + delta:.3f}\t{count}\t{score:.3f}"


def proposals():
    lines = ["reel\tfile_start_s\tfile_end_s\tget_start_s\twindows\tpeak"]
    for path in sorted(CACHE.glob("check-*.tsv")):
        lines.extend(propose(path))
    (CACHE / "proposed.tsv").write_text("\n".join(lines) + "\n", newline="\n")


if __name__ == "__main__":
    maps = {int(r["reel"][:3]): r for r in json.loads(DRIFT.read_text())["reels"]}
    for r in json.loads(
        (HERE / "MISSION_DATA/15/catalog/sg_web/late_maps.json").read_text()
    ).values():
        maps[int(r["reel"][:3])] = r
    for number, start, end, lo, hi in WINDOWS:
        if not (CACHE / f"{number}-AAA.s16").exists() or number not in maps:
            continue
        path = CACHE / f"check-{number}-{start}.tsv"
        if path.exists():
            continue
        rows = list(scan(number, start, end, lo, hi, maps[number]))
        print(number, start, len(rows), flush=True)
        path.write_text("\n".join(rows) + "\n", newline="\n")
    proposals()
