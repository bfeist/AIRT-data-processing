"""Screen BBC transfers against original DVD pictures and scheduled SG audio."""

import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import av
import cv2
import numpy as np
from scipy.signal import resample_poly
from video_sources import CATALOG, ROOT, media_path, read_table, sources, write_table

WORK = ROOT / ".local/video/bbc"
LOCAL = WORK.parent


def pictures(path, dest):
    with av.open(str(path)) as f:
        video = f.streams.video[0]
        frames = []
        for t in range(0, int(video.duration * video.time_base), 30):
            f.seek(t * 1000000)
            frame = next(f.decode(video))
            if abs(frame.time - t) >= 0.05:
                raise ValueError((path, t, frame.time))
            frames.append(
                cv2.resize(
                    frame.to_ndarray(format="gray")[-576:],
                    (128, 96),
                    interpolation=cv2.INTER_AREA,
                )
            )
        np.save(dest, frames)


def unpack(raw, mov):
    if mov:
        # Eight little-endian AES3 slots per sample. Channel in low nibble,
        # signed audio in bits 4..27, flags in high nibble.
        words = np.frombuffer(raw, "<i4").reshape(-1, 8)
        if not np.all((words & 15) == np.arange(8)):
            raise ValueError("Unexpected AES3 channel order")
        return (words[:, :4] & ~15) << 4
    samples = np.frombuffer(raw, "u1").reshape(-1, 4, 3)
    return samples.astype("i") @ np.array([256, 65536, 16777216], "i")


def audio(f, t, mov, length=10):
    f.seek(t * 1000000)
    data = []
    start = None
    for pkt in f.demux(audio=0):
        if pkt.pts is None:
            continue
        if start is None:
            start = pkt.pts
            end = start
        if pkt.pts != end or pkt.time_base * 48000 != 1:
            raise ValueError("Audio clock discontinuity")
        data.append(bytes(pkt))
        end += pkt.duration
        if end >= (t + length) * 48000:
            break
    x = unpack(b"".join(data), mov)
    i = t * 48000 - start
    if i < 0 or len(x) < i + length * 48000 or len(x) != end - start:
        raise ValueError("Incomplete audio window")
    return resample_poly(x[i : i + length * 48000].astype("f") / 2**31, 1, 6, axis=0)


def sample(row):
    path = media_path(row)
    key = path.stem.split("_")[-1]
    dest = WORK / f"{key}.npy"
    if not dest.exists():
        pictures(path, dest)
    with av.open(str(path)) as f:
        for t in range(240, int(float(row["video_duration_s"])) - 10, 240):
            dest = WORK / f"{key}_{t}.npz"
            if not dest.exists():
                np.savez(dest, y=audio(f, t, path.suffix == ".mov"))


def dvd_frames():
    for path in sorted((LOCAL / "chapters").glob("*.gray")):
        yield path.stem, np.memmap(path, "B", "r").reshape(-1, 96, 128)
    for n in range(1, 9):
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(LOCAL / f"direct/{n}.mkv"),
                "-vf",
                "fps=1,scale=128:96:flags=area,format=gray",
                "-f",
                "rawvideo",
                "-",
            ]
        )
        yield f"D1T4C01A{n}", np.frombuffer(raw, "B").reshape(-1, 96, 128)


def repeats(rows):
    """Report inclusive sample bounds only. Never infer clean footage between runs."""
    run = []
    for row in [*rows, None]:
        if run:
            last = run[-1]
            if (
                row is None
                or row["source"] != last["source"]
                or row["dvd"] != last["dvd"]
                or float(row["correlation"]) < 0.80
                or int(row["file_s"]) - int(last["file_s"]) != 30
                or abs(float(row["dvd_s"]) - float(last["dvd_s"]) - 30) > 3
            ):
                if len(run) >= 2:
                    yield {
                        "source": last["source"],
                        "first_sample_s": run[0]["file_s"],
                        "last_sample_s": last["file_s"],
                        "dvd": last["dvd"],
                        "dvd_first_s": run[0]["dvd_s"],
                        "dvd_last_s": last["dvd_s"],
                        "samples": len(run),
                        "decision": "exclude",
                    }
                run = []
        if row and float(row["correlation"]) >= 0.80:
            run.append(row)


def picture_matches(q, index):
    import torch

    def vectors(x, margin):
        if len(x) > 512:
            return torch.cat(
                [vectors(x[i : i + 512], margin) for i in range(0, len(x), 512)]
            )
        a = torch.as_tensor(np.array(x), device="cuda", dtype=torch.float32)
        a = a[:, None, margin:-margin, margin:-margin]
        a = torch.nn.functional.interpolate(a, (20, 28), mode="area").flatten(1)
        a -= a.mean(1, keepdim=True)
        a[a.std(1) < 5] = 0
        return torch.nn.functional.normalize(a).half()

    refs, times = [], []
    for sid, frames in dvd_frames():
        if len(frames):
            refs.append(vectors(frames, 10))
            times.extend((sid, i + 0.5) for i in range(len(frames)))
    ref = torch.cat(refs)
    scores = []
    for margin in (6, 10, 14):
        for_query = []
        for batch in vectors(q, margin).split(256):
            value, pos = (batch @ ref.T).max(1)
            for_query.extend(zip(value.tolist(), pos.tolist()))
        scores.append(for_query)
    rows = []
    for (sid, t), choices in zip(index, zip(*scores)):
        score, j = max(choices)
        dvd, at = times[j]
        rows.append(
            {
                "source": sid,
                "file_s": t,
                "dvd": dvd,
                "dvd_s": at,
                "correlation": round(score, 4),
            }
        )
    return rows


def compare(names):
    queries, index = [], []
    for key, sid in names.items():
        frames = np.load(WORK / f"{key}.npy")
        queries.append(frames)
        index.extend((sid, i * 30) for i in range(len(frames)))
    q = np.concatenate(queries)
    rows = picture_matches(q, index)
    write_table(WORK / "pictures.tsv", rows)
    write_table(WORK / "repeats.tsv", list(repeats(rows)))


def check_cuts():
    """Screen the finished broadcast pictures against the DVD library at 2 fps."""
    queries, index = [], []
    for cut in read_table(CATALOG / "bbc_cuts.tsv"):
        path = LOCAL / "finished/A15" / (cut["id"] + ".mp4")
        with av.open(str(path)) as f:
            for n, frame in enumerate(f.decode(video=0)):
                if n % 25 == 0:
                    queries.append(
                        cv2.resize(
                            frame.to_ndarray(format="gray"),
                            (128, 96),
                            interpolation=cv2.INTER_AREA,
                        )
                    )
                    index.append(
                        (cut["source"], round(float(cut["in_s"]) + frame.time, 3))
                    )
    write_table(WORK / "cut_pictures.tsv", picture_matches(np.stack(queries), index))


def sync(names):
    import torch
    from video_dvd_sync import features, search, windows

    queries, index = [], []
    for key, sid in names.items():
        for path in sorted(WORK.glob(f"{key}_*.npz")):
            t = int(path.stem.split("_")[1])
            for ch, x in enumerate(np.load(path)["y"].T):
                queries.append(windows(features(x), 320))
                index.append((sid, t + 4, ch))
    rows = []
    for i, get, score, file in search(torch.cat(queries), -10000, 1070000):
        sid, t, ch = index[i]
        rows.append(
            {
                "source": sid,
                "file_s": t,
                "channel": ch,
                "get_s": get,
                "correlation": round(score, 4),
                "reference": file,
            }
        )
    write_table(
        WORK / "hits.tsv",
        rows,
        ["source", "file_s", "channel", "get_s", "correlation", "reference"],
    )


def pilots():
    import torch
    from video_dvd_sync import features, search, windows

    for sid, t, n, lo, hi in [
        ("BBC-DA7265", 1140, 160, 533000, 537000),
        ("BBC-DA7329", 1610, 88, 615000, 620000),
        ("BBC-H-LCA1137L-01", 1530, 100, -250, 250),
        ("BBC-DA7436", 1980, 100, 1062000, 1063400),
    ]:
        path = media_path(sources()[sid])
        dest = WORK / f"pilot-{sid}.npy"
        if not dest.exists():
            with av.open(str(path)) as f:
                y = np.vstack(
                    [
                        audio(f, i, path.suffix == ".mov", min(10, t + n - i))
                        for i in range(t, t + n, 10)
                    ]
                )
                np.save(dest, y)
        q = [windows(features(x), 160) for x in np.load(dest).T]
        hits = list(search(torch.cat(q), lo, hi))
        write_table(
            dest.with_suffix(".tsv"),
            [
                {
                    "channel": i // len(q[0]),
                    "file_s": t + 4 + (i % len(q[0])) * 4,
                    "get_s": g,
                    "correlation": s,
                    "reference": r,
                }
                for i, g, s, r in hits
            ],
            ["channel", "file_s", "get_s", "correlation", "reference"],
        )


def check_clip(clip, excluded):
    sid = clip["source"]
    a, b = float(clip["in_s"]), float(clip["out_s"])
    if not 0 <= a < b or clip["status"] != "review":
        raise ValueError("Invalid review interval")
    for r in excluded:
        if (
            r["source"] == sid
            and a <= float(r["last_sample_s"])
            and b > float(r["first_sample_s"])
        ):
            raise ValueError(f"Overlaps DVD {r['dvd']}")
    hits = read_table(WORK / f"pilot-{sid}.tsv")
    points = [
        (float(h["file_s"]), float(h["get_s"]))
        for h in hits
        if h["channel"] == clip["audio_channel"]
        and h["reference"] == clip["reference"]
        and float(clip["fit_first_s"])
        <= float(h["file_s"])
        <= float(clip["fit_last_s"])
    ]
    if len(points) < 3 or len(points) != int(clip["markers"]):
        raise ValueError("Missing markers")
    x, y = np.array(sorted(points)).T
    m, c = np.polyfit(x, y, 1)
    if (
        max(np.diff(x)) > 20
        or x[0] > a
        or x[-1] < b
        or max(abs(m * x + c - y)) > 0.125
        or not 0.95 <= m <= 1.05
        or abs(1 / m - float(clip["file_per_get"])) > 1e-8
        or abs(m * a + c - float(clip["get_start_s"])) > 1e-5
        or abs(m * b + c - float(clip["get_end_s"])) > 1e-5
    ):
        raise ValueError("Review clock changed")


def render():
    inventory = sources()
    excluded = read_table(CATALOG / "bbc_repeats.tsv")
    for clip in read_table(CATALOG / "bbc_review.tsv"):
        check_clip(clip, excluded)
        path = media_path(inventory[clip["source"]])
        out = WORK / clip["filename"]
        if out.exists():
            continue
        crop = "crop=720:576:0:32," if path.suffix == ".mxf" else ""
        tmp = out.with_suffix(".part.mp4")
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-n",
                "-ss",
                clip["in_s"],
                "-i",
                str(path),
                "-t",
                str(float(clip["out_s"]) - float(clip["in_s"])),
                "-map",
                "0:v:0",
                "-map_metadata",
                "-1",
                "-write_tmcd",
                "0",
                "-vf",
                crop + "bwdif=parity=tff,scale=720:576,setsar=16/15",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "16",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(tmp),
            ],
            check=True,
        )
        tmp.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=["sample", "compare", "sync", "pilots", "render", "check-cuts"],
    )
    args = parser.parse_args()
    WORK.mkdir(exist_ok=True, parents=True)
    rows = [r for r in sources().values() if r["family"] == "bbc"]
    names = {Path(r["filename"]).stem.split("_")[-1]: r["source"] for r in rows}
    if len(names) != len(rows):
        raise ValueError("Repeated BBC cache key")
    if args.action == "sample":
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(sample, rows))
    elif args.action == "check-cuts":
        check_cuts()
    elif args.action == "render":
        render()
    elif args.action == "pilots":
        pilots()
    elif args.action == "compare":
        compare(names)
    else:
        sync(names)
