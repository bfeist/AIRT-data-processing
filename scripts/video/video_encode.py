"""Encode the reviewed Apollo 15 DVD selections at native field cadence."""
import math
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from video_dvd import WORK, LOCAL
from video_sources import CATALOG, read_table
from video_stage import verify

FINISHED = LOCAL / "finished"


def selections():
    pilots = {r["source"]: r for r in read_table(CATALOG / "clips.tsv")}
    for i, r in enumerate(read_table(CATALOG / "dvd_pilot.tsv"), 1):
        edit = pilots[r["source"]]
        assert all(float(edit[k]) == float(r[k]) for k in ("in_s", "out_s"))
        yield edit["id"], LOCAL / "direct" / f"{i}.mkv", edit
    for r in read_table(CATALOG / "dvd_review.tsv"):
        assert r["status"] == "review"
        key = r["source"].lower() + "-" + str(round(float(r["in_s"]) * 1000))
        yield key, WORK / (r["source"] + ".mkv"), r


def encode(item):
    key, src, row = item
    a, b = float(row["in_s"]), float(row["out_s"])
    dst = FINISHED / "A15" / (key + ".mp4")
    count = math.ceil((b-a)*60000/1001)
    tmp = dst.with_suffix(".part.mp4")
    if not dst.exists():
        filters = (f"bwdif=mode=send_field,trim=start={a},"
                   "settb=1001/60000,setpts=N,setsar=8/9")
        subprocess.run([
            "ffmpeg", "-nostdin", "-y", "-v", "error", "-xerror",
            "-copyts", "-start_at_zero", "-ss", str(max(0,a-2)),
            "-threads", "3", "-i", str(src), "-map", "0:v:0",
            "-map_metadata", "-1", "-map_chapters", "-1",
            "-filter_threads", "3", "-vf", filters, "-frames:v", str(count),
            "-r", "60000/1001", "-c:v", "h264_nvenc", "-preset", "p4",
            "-rc", "vbr", "-cq", "20", "-b:v", "0", "-maxrate", "6M",
            "-bufsize", "12M", "-g", "60", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(tmp)
        ], check=True)
        verify(tmp, b-a)
        tmp.rename(dst)
    verify(dst,b-a)
    print(key, count, flush=True)


if __name__ == "__main__":
    (FINISHED / "A15").mkdir(exist_ok=True, parents=True)
    items = list(selections())
    assert len(set(i[0] for i in items)) == len(items)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(encode, items))
