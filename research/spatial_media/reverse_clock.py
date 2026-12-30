"""Countercheck the EVA 2 flag exchange on the PAL master and two SG fits."""

import csv
import hashlib
import io
import json
import zipfile

import av
import cv2
import numpy as np
from reverse_people import OUT, ROWS, D, get

archive = "N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/Video edit and review.zip"
pal = "O:/BBC Apollo Coverage/Apollo 15/DA7265.mxf"


def fit(z, name, source):
    data = z.read("video/" + name)
    records = [
        r
        for r in csv.DictReader(io.StringIO(data.decode()), delimiter="\t")
        if r["source"] == source
        and 536125 < float(r["get_s"]) < 536255
        and float(r["correlation"]) >= 0.4
    ]
    assert {r["reference"] for r in records} == {"SG_audio/A15_SG_573-AAA.mp3"}
    x, y = np.array([[float(r["file_s"]), float(r["get_s"])] for r in records]).T
    m, b = np.polyfit(x, y, 1)
    return {
        "member": name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "n": len(x),
        "rate": m,
        "base": b,
        "max_residual": float(max(abs(y - m * x - b))),
        "matches": records,
    }


def run():
    with zipfile.ZipFile(archive) as z:
        broadcast = fit(z, "bbc/dense/BBC-DA7265.audio.tsv", "BBC-DA7265")
        dvd = fit(z, "chapters/D4T2.hits.tsv", "D4T2C21A1")
    frames = np.load(D / "84.npy", "r")
    records = []
    tiles = []
    with av.open(pal) as v:
        s = v.streams.video[0]
        assert s.start_time == 0 and float(s.time_base) == 0.04
        for elapsed in [
            8,
            9,
            10,
            11,
            17,
            20,
            39,
            40,
            41,
            42,
            43,
            44,
            45,
            52,
            56,
            57,
            58,
            59,
            60,
            62,
            63,
            64,
            65,
            68,
        ]:
            t = 536160 + elapsed
            j = round((t - broadcast["base"]) / broadcast["rate"] * 25)
            v.seek(j, stream=s)
            frame = next(f for f in v.decode(s) if f.pts >= j)
            assert frame.pts == j
            raw = frame.to_ndarray(format="gray")
            assert raw.shape == (608, 720)
            im = cv2.resize(raw[32:], (320, 240), interpolation=cv2.INTER_AREA)
            k = round((t - ROWS[84]["start"]) * 4 * ROWS[84]["rate"])
            records.append(
                [
                    elapsed,
                    j,
                    broadcast["base"] + j / 25 * broadcast["rate"],
                    k,
                    get(84, k),
                    dvd["base"] + (6 + k / 4) * dvd["rate"],
                    hashlib.sha256(raw).hexdigest(),
                ]
            )
            pair = np.hstack(
                [cv2.equalizeHist(a[18:193, 60:205]) for a in [frames[k], im]]
            )
            cv2.putText(pair, f"+{elapsed}  DVD    PAL", (4, 165), 0, 0.48, 255, 1)
            tiles.append(pair)
    result = {
        "pal": pal,
        "disc": dvd,
        "broadcast": broadcast,
        "columns": "after_1485600 pal_frame pal_get cut84_sample index_get dvd_get pal_luma_sha256",
        "records": records,
    }
    (OUT / "reverse_clock.json").write_bytes(
        (json.dumps(result, indent=2) + "\n").encode()
    )
    cv2.imwrite(
        str(OUT / "reverse_clock.jpg"),
        np.vstack([np.hstack(tiles[j : j + 4]) for j in range(0, len(tiles), 4)]),
    )
    print([(a["n"], a["max_residual"]) for a in (broadcast, dvd)])


if __name__ == "__main__":
    run()
