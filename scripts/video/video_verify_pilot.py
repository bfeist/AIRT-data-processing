"""Compare the Apollo 15 pilot with local DVD stream copies (see README)."""

import hashlib
import subprocess
from functools import lru_cache

import numpy as np
from video_sources import CATALOG, ROOT, read_table, write_table
from video_sync import anchors, reference, soundtrack
from video_timeline import fit

LOCAL = ROOT / ".local/video"
DIRECT = LOCAL / "direct"
FPS = 60000 / 1001


def frames(path):
    fields = "separatefields," if path.suffix == ".mkv" else ""
    data = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(path),
            "-an",
            "-vf",
            fields + "fps=60000/1001,scale=96:72:flags=area,format=gray",
            "-f",
            "rawvideo",
            "-",
        ]
    )
    return np.frombuffer(data, np.uint8).reshape(-1, 72, 96)


@lru_cache(maxsize=1)
def search(lo, hi):
    return reference(lo, hi)


def compare(clip, number, a, b, hits, pilot):
    sid = clip["source"]
    lo, hi = (float(clip[k]) for k in ("in_s", "out_s"))
    start, end = (int(np.ceil(t * FPS)) for t in (lo, hi))
    if end > min(len(a), len(b)):
        raise ValueError(f"{sid}: missing picture")
    diff = np.abs(a[start:end].astype(np.int16) - b[start:end]).mean(axis=(1, 2))
    launch = number <= 8
    interval = (float(clip["fit_in_s"]), float(clip["fit_out_s"])) if launch else None
    # The launch end fade matches an unrelated SG transition. See PROGRESS.md.
    kept = [r for r in hits if not (launch and float(r["file_s"]) == 116)]
    x, y, quality = fit(kept, lo, hi, interval)
    u, v, _ = fit(pilot, lo, hi, interval)
    return {
        "source": sid,
        "disc": 1 if launch else 4,
        "title": 4 if launch else 2,
        "angle": number if launch else 1,
        "chapter_start": 2 if number == 10 else 1,
        "chapter_end": 6 if number == 10 else 1,
        "in_s": lo,
        "out_s": hi,
        "first_field": start,
        "end_field_exclusive": end,
        "fields": len(diff),
        "mean_mae": round(float(diff.mean()), 4),
        "max_mae": round(float(diff.max()), 4),
        "peak_field": int(start + diff.argmax()),
        "anchors": quality["anchors"],
        "dvd_get_in_s": round(float(x), 6),
        "dvd_get_out_s": round(float(y), 6),
        "delta_in_ms": round(float(x - u) * 1000, 3),
        "delta_out_ms": round(float(y - v) * 1000, 3),
    }


def main():
    clips = {r["source"]: r for r in read_table(CATALOG / "clips.tsv")}
    pilot = read_table(CATALOG / "anchors.tsv")
    checks, hits = [], []
    ids = [f"D01-T04-A{i:02}" for i in range(1, 9)] + ["D04-T02-P01", "D04-T02-P02"]
    for number, sid in enumerate(ids, 1):
        dvd = DIRECT / f"{number}.mkv"
        lo, hi = {9: (521600, 522400), 10: (523700, 525200)}.get(number, (-100, 200))
        ref, spans = search(lo, hi)
        data = soundtrack(dvd, 0)
        digest = hashlib.sha256(data).hexdigest()
        old = [r for r in pilot if r["source"] == sid and r["stream"] == "0"]
        times = {float(r["file_s"]): r["get_s"] for r in old}
        measured = list(anchors(data, 0, ref, spans, lo, 4 if number <= 8 else 8))
        for hit in measured:
            hits.append(
                dict(
                    source=sid,
                    **hit,
                    pilot_get_s=times.get(hit["file_s"], ""),
                    pcm_sha256=digest,
                )
            )
        check = compare(
            clips[sid],
            number,
            frames(dvd),
            frames(LOCAL / "input" / (sid + ".mp4")),
            measured,
            old,
        )
        checks.append(check)
        print(sid, check["fields"], check["max_mae"], flush=True)
    write_table(DIRECT / "dvd_audio.tsv", hits)
    write_table(DIRECT / "dvd_pilot.tsv", checks)


if __name__ == "__main__":
    main()
