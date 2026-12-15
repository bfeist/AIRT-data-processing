"""Encode the reviewed Apollo 15 DVD and broadcast selections at native field cadence."""

import math
import subprocess
from concurrent.futures import ThreadPoolExecutor

from video_dvd import LOCAL, WORK
from video_sources import CATALOG, media_path, read_table, sources
from video_stage import verify
from video_timeline import broadcast_edits, dvd_id

FINISHED = LOCAL / "finished"


def selections():
    pilots = {r["source"]: r for r in read_table(CATALOG / "clips.tsv")}
    for r in read_table(CATALOG / "dvd_pilot.tsv"):
        i = int(r["angle"]) if r["disc"] == "1" else 8 + int(r["chapter_start"])
        edit = pilots[r["source"]]
        assert all(float(edit[k]) == float(r[k]) for k in ("in_s", "out_s"))
        yield edit["id"], LOCAL / "direct" / f"{i}.mkv", edit
    for r in read_table(CATALOG / "dvd_review.tsv"):
        assert r["status"] == "review"
        key = dvd_id(r)
        yield key, WORK / (r["source"] + ".mkv"), r

    inventory = sources()
    for r in broadcast_edits(CATALOG):
        yield r["id"], media_path(inventory[r["source"]]), r


def frame_count(row):
    duration = float(row["out_s"]) - float(row["in_s"])
    if row["source"].startswith("BBC-"):
        return round(duration * 50)
    return math.ceil(duration * 60000 / 1001)


def encode(item):
    key, src, row = item
    a, b = float(row["in_s"]), float(row["out_s"])
    dst = FINISHED / "A15" / (key + ".mp4")
    count = frame_count(row)
    pal = row["source"].startswith("BBC-")
    tmp = dst.with_suffix(".part.mp4")
    if not dst.exists():
        filters = (
            f"bwdif=mode=send_field,trim=start={a},settb=1001/60000,setpts=N,setsar=8/9"
        )
        if pal:
            crop = "crop=720:576:0:32," if src.suffix.lower() == ".mxf" else ""
            filters = (
                crop
                + f"bwdif=mode=send_field:parity=tff,trim=start={a},settb=1/50,setpts=N,setsar=16/15"
            )
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-v",
                "error",
                "-xerror",
                "-copyts",
                "-start_at_zero",
                "-ss",
                str(max(0, a - 2)),
                "-threads",
                "3",
                *(["-apply_cropping", "none"] if pal else []),
                "-i",
                str(src),
                "-map",
                "0:v:0",
                "-map_metadata",
                "-1",
                "-map_chapters",
                "-1",
                "-write_tmcd",
                "0",
                "-filter_threads",
                "3",
                "-vf",
                filters,
                "-frames:v",
                str(count),
                "-r",
                "50" if pal else "60000/1001",
                "-c:v",
                "h264_nvenc",
                "-preset",
                "p4",
                "-rc",
                "vbr",
                "-cq",
                "20",
                "-b:v",
                "0",
                "-maxrate",
                "6M",
                "-bufsize",
                "12M",
                "-g",
                "50" if pal else "60",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(tmp),
            ],
            check=True,
        )
        verify(tmp, b - a)
        tmp.rename(dst)
    verify(dst, b - a)
    print(key, count, flush=True)


if __name__ == "__main__":
    (FINISHED / "A15").mkdir(exist_ok=True, parents=True)
    items = list(selections())
    assert len({i[0] for i in items}) == len(items)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(encode, items))
