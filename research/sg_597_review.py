"""Fit IA 597 against NARA 653 track 3 and check both scheduled CAPCOM joins."""

import csv
import hashlib
import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import sg_653_clock as reader
from scipy.optimize import least_squares
from sg_105_tail import features, match

p = reader.OUT.parent / "sg-597-review"
zero = 966422.126
tr3 = 0.00844


def prepare():
    """Restore verified clock evidence and decode the three source recordings."""
    archive = Path("N:/Projects/Apollo/Mission Data/Apollo 15/Processing records")
    p.mkdir(parents=True, exist_ok=True)
    with (archive / "Contents.tsv").open(encoding="utf8") as f:
        records = {
            r["local_relative_path"]: r
            for r in csv.DictReader(f, delimiter="\t")
            if r["archive"] == "SG timing and review.zip"
        }
    with ZipFile(archive / "SG timing and review.zip") as z:
        for name in ("candidate.npz", "sources.tsv"):
            item = f"airt15/sg-653/{name}"
            data = z.read(item)
            if hashlib.sha256(data).hexdigest() != records[item]["sha256"]:
                raise ValueError(f"Archive checksum mismatch for {item}")
            (p / name).write_bytes(data)
    with (p / "sources.tsv").open(encoding="utf8") as f:
        records = {r["file"]: r for r in csv.DictReader(f, delimiter="\t")}
    for key, source in {
        "ia": reader.SOURCES["597"],
        "tr3": reader.SOURCES["tr3"],
        "ch15": reader.SOURCES["CH15"],
    }.items():
        receipt = records[source.name]
        with source.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != receipt["sha256"]:
                raise ValueError(f"Source checksum changed for {source}")
        target = p / f"{key}.s16"
        tmp = target.with_suffix(".part")
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-i",
                str(source),
                "-ar",
                "8000",
                "-ac",
                "1",
                "-f",
                "s16le",
                "-y",
                str(tmp),
            ],
            check=True,
        )
        if tmp.stat().st_size != int(receipt["bytes"]):
            raise ValueError(f"Decoded sample count changed for {source}")
        tmp.replace(target)


def raw(n):
    return np.memmap(p / f"{n}.s16", dtype="<i2", mode="r")


def desc(x, a, b):
    return features(x[round(a * 8000) : round(b * 8000)].astype("f") / 32768)


def scan(seconds=range(4, 11524, 6), width=4):
    with np.load(p / "candidate.npz") as d:
        t, g = d["file_s"], d["get_s"]
    x, y = raw("ia"), raw("tr3")
    for start in range(0, 11526, 300):
        first = max(start - width, 0)
        last = min(start + 300 + width, 11526)
        q = desc(x, first, last)
        a, b = np.interp([zero + first, zero + last], g, t).astype(int) + [-30, 30]
        z = desc(y, a, b)
        for u in seconds:
            if (
                not start <= u < start + 300
                or not first + width / 2 <= u < last - width / 2
            ):
                continue
            j = round((u - first - width / 2) * 40)
            k = round((np.interp(zero + u, g, t) - a) * 40)
            lo = max(0, k - 900)
            pos, s, o = match(q[:, j : j + width * 40], z[:, lo : k + 900])
            sec = pos + a + lo / 40
            gg = np.interp(sec, t, g) + tr3
            yield [
                u,
                round(sec, 4),
                round(gg, 5),
                round(gg - zero - u, 5),
                round(s, 4),
                round(o, 4),
            ]


def write(name, rows, position="tr3_s"):
    with (p / name).open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["ia_s", position, "reference_get", "delta_s", "score", "runner_up"])
        w.writerows(rows)


def read(name):
    return np.genfromtxt(p / name, names=True, delimiter="\t")


def strong(r):
    return r[(r["score"] >= 0.5) & (r["score"] - r["runner_up"] >= 0.08)]


def joins():
    x, z = raw("ia"), raw("ch15")
    origin = 951306.0571
    for lo, hi in [(0, 180), (11240, 11698)]:
        q = desc(x, lo, hi)
        start = int(zero + lo - origin) - 40
        f = desc(z, start, int(zero + hi - origin) + 40)
        result = []
        for u in range(lo + 2, hi - 2, 2):
            i = (u - lo - 2) * 40
            j = round((zero + u - origin - start) * 40)
            a = j - 800
            pos, s, o = match(q[:, i : i + 160], f[:, a : j + 800])
            if s >= 0.5 and s - o >= 0.08:
                gg = pos + start + a / 40 + origin
                result.append(
                    [
                        u,
                        round(gg - origin, 4),
                        round(gg, 5),
                        round(gg - zero - u, 5),
                        round(s, 4),
                        round(o, 4),
                    ]
                )
        print(lo, len(result), result[:3], result[-3:])
        write(f"ia-ch15-{lo}.tsv", result, position="ch15_s")


def fit():
    d = strong(read("ia-to-tr3.tsv"))
    u, y = d["ia_s"], d["delta_s"]
    reliable = (u <= 6929) | ((u >= 6938) & (u <= 9939)) | (u >= 9945)
    test = (u // 60) % 5 == 2

    def basis(t, degree):
        x = t / 11500
        return np.column_stack(
            [x**i for i in range(degree + 1)]
            + [(t >= 6934).astype(float), (t >= 9942).astype(float)]
        )

    rows = []
    for deg in (2, 3):
        a = basis(u, deg)
        train = reliable & ~test
        m = least_squares(
            lambda z, design=a[train], observed=y[train]: design @ z - observed,
            np.zeros(a.shape[1]),
            loss="soft_l1",
            f_scale=0.03,
        ).x
        e = a @ m - y
        val = e[reliable & test]
        e[train]
        print(
            deg,
            m.round(5),
            len(val),
            np.percentile(abs(val), [50, 90, 95, 100]).round(4),
        )
        rows.append((deg, m, e))
    deg, m, e = rows[-1]
    for i, j in [(0, 6930), (6937, 9941), (9943, 11525)]:
        mask = reliable & test & (u >= i) & (u < j)
        print(i, j, sum(mask), np.percentile(abs(e[mask]), [50, 95, 100]).round(4))
    for z in [u.min(), 6929, 6938, 9939, 9945, u.max(), 11527]:
        print(z, round(float((basis(np.array([z]), deg) @ m)[0]), 5))
    record = {
        "ia_index_get_at_zero": 966422.126,
        "tr3_clock_voice_offset_s": 0.00844,
        "ia_scale_s": 11500,
        "polynomial_coefficients_in_ascending_order": m[:-2].tolist(),
        "programme_steps_s": m[-2:].tolist(),
        "programme_switch_centers_s": [6934, 9942],
        "ambiguous_query_centers_s": [[6930, 6937], [9940, 9944]],
        "measurement_first_s": int(u.min()),
        "measurement_last_s": int(u.max()),
        "train": int(sum(reliable & ~test)),
        "heldout": int(sum(reliable & test)),
        "heldout_p95_abs_error_s": float(np.percentile(abs(e[reliable & test]), 95)),
    }
    (p / "fit.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    with (p / "residuals.tsv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow([*d.dtype.names, "split", "predicted_delta_s", "residual_s"])
        for r, h, ok, rerr in zip(d, test, reliable, e):
            w.writerow(
                [
                    *list(r),
                    "boundary" if not ok else "heldout" if h else "train",
                    round(r["delta_s"] + rerr, 5),
                    round(rerr, 5),
                ]
            )


if __name__ == "__main__":
    prepare()
    write("ia-to-tr3.tsv", scan())
    write(
        "ia-boundaries.tsv", scan(list(range(6905, 6966)) + list(range(9900, 9995)), 2)
    )
    fit()
    joins()
