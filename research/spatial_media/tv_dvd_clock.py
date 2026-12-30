"""Independent transfer, MOCR and SG clock checks. No publication changes."""

import csv
import hashlib
import io
import json
import subprocess
import zipfile

import numpy as np
from scipy import signal
from tv_held import DISCS
from tv_scan import MEDIA, OUT, ROOT

D = ROOT / ".local/tv_dvd"


def source(name):
    if name.startswith("DVD"):
        return [
            "-f",
            "dvdvideo",
            "-title",
            "2",
            "-angle",
            "1",
            "-chapter_start",
            "2",
            "-chapter_end",
            "2",
            "-i",
            (DISCS / "APOLLO 15 D6.dvdmedia").as_posix(),
            "-t",
            "25",
        ]
    return [
        "-ss",
        "1240" if name == "live" else "2007",
        "-i",
        "O:/BBC Apollo Coverage/Apollo 15/DA7329.mxf",
        "-t",
        "20",
    ]


def frames(name):
    p = D / (name + ".raw")
    if not p.exists():
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            *source(name),
            "-an",
            "-map",
            "0:v:0",
            "-vf",
            ("" if name == "DVD" else "crop=720:576:0:32,")
            + "scale=640:480:flags=area",
            "-pix_fmt",
            "gray",
            "-fps_mode",
            "passthrough",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
        data = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=True,
        )
        p.write_bytes(data.stdout)
    return np.memmap(p, dtype="u1", mode="r").reshape(-1, 480, 640)


def sound(rel, start_get, offset, length):
    p = D / (rel.split("/")[-1] + str(start_get) + ".raw")
    if not p.exists():
        p.write_bytes(
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-ss",
                    str(start_get - offset),
                    "-i",
                    str(MEDIA / rel),
                    "-t",
                    str(length),
                    "-ar",
                    "4000",
                    "-ac",
                    "1",
                    "-f",
                    "f32le",
                    "pipe:1",
                ],
                stdout=subprocess.PIPE,
                check=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout
        )
    a = np.fromfile(p, "<f4")
    return signal.sosfilt(
        signal.butter(3, [300, 1500], fs=4000, btype="bandpass", output="sos"), a
    )


def compare():
    data = []
    for start in [617700, 617760, 617810, 617880, 617940]:
        sg = sound("SG_audio/A15_SG_579-AAA.mp3", start, 612463.125 - 3797.087, 30)
        mocr = sound(
            "MOCR_audio/T510097/A15_T510097_CH15.mp3",
            start - 10,
            612463.125 - 5555.955,
            50,
        )
        for i in range(0, 30, 5):
            t = sg[i * 4000 : (i + 5) * 4000]
            c = signal.correlate(mocr, t, mode="valid")
            s = np.r_[0, (mocr**2).cumsum()]
            cor = c / np.sqrt((s[len(t) :] - s[: -len(t)]) * (t @ t) + 1e-20)
            j = np.abs(cor).argmax()
            data.append(
                [start + i, round(j / 4000 - 10 - i, 5), round(float(cor[j]), 3)]
            )

    return data


def read_archive():
    archive = "N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/Video edit and review.zip"
    names = [f"chapters/D{d}T2.hits.tsv" for d in [3, 5, 6]] + [
        "bbc/dense/BBC-DA7329.audio.tsv"
    ]
    with zipfile.ZipFile(archive) as z:
        source = {name: z.read("video/" + name) for name in names}
    digest = {key: hashlib.sha256(data).hexdigest() for key, data in source.items()}
    records = [
        r
        for data in source.values()
        for r in csv.DictReader(io.StringIO(data.decode()), delimiter="\t")
    ]
    return digest, records


def line(rows, source, start, end):
    subset = [
        r
        for r in rows
        if r["source"] == source
        and start <= float(r["file_s"]) <= end
        and float(r["correlation"]) >= 0.4
        and r.get("stream", "0") == "0"
    ]
    if len(subset) < 2:
        return {"source": source, "matches": len(subset)}
    x, y = np.array([[float(r["file_s"]), float(r["get_s"])] for r in subset]).T
    slope, base = np.polyfit(x, y, 1)
    return {
        "source": source,
        "matches": len(x),
        "t0": x[0],
        "t1": x[-1],
        "get_intercept": round(base, 6),
        "get_per_file": round(slope, 9),
        "max_s": round(max(abs(y - (slope * x + base))), 4),
    }


def rise(name, clock, start, rate):
    raw = frames(name)
    crop = raw[:, 210:400, 180:340]
    b = np.median(crop[:100], axis=0)
    error = abs(crop - b).mean(axis=(1, 2))
    events = []
    for threshold in [8, 15, 25, 35, 45, 50]:
        i = np.flatnonzero(
            (error[:-2] > threshold)
            & (error[1:-1] > threshold)
            & (error[2:] > threshold)
        )[0]
        t = start + i / rate
        get = clock["get_intercept"] + clock["get_per_file"] * t
        events.append(
            [threshold, int(i), round(t, 4), round(get, 4), round(get - 617843.2, 4)]
        )
    return {"data_sha256": hashlib.sha256(raw).hexdigest(), "events": events}


def main():
    D.mkdir(parents=True, exist_ok=True)
    digest, records = read_archive()
    clocks = [
        line(records, *item)
        for item in [
            ("D6T2C02A1", 4, 44),
            ("BBC-DA7329", 1240, 1260),
            ("BBC-DA7329", 2007, 2027),
            ("D3T2C02A1", 32, 72),
            ("D5T2C38A1", 4, 177),
            ("D5T2C39A1", 8, 269),
            ("D5T2C39A1", 280, 661),
            ("D6T2C01A1", 2540, 2580),
            ("D6T2C02A1", 100, 176),
            ("D6T2C02A1", 192, 230),
            ("D6T2C03A1", 4, 60),
            ("D6T2C09A1", 0, 680),
        ]
    ]
    events = {
        k: rise(k, c, s, r)
        for k, c, s, r in zip(
            ["DVD", "live", "replay"], clocks, [0, 1240, 2007], [30000 / 1001, 25, 25]
        )
    }
    voice = compare()
    result = {
        "archive_hashes": digest,
        "clocks": clocks,
        "events": events,
        "mocr_checks": voice,
    }
    (OUT / "tv_dvd_clock.json").write_bytes(
        (json.dumps(result, indent=2) + "\n").encode()
    )


if __name__ == "__main__":
    main()
