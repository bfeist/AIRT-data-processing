"""Station 7 rover TV evidence sampled only within the indexed camera runs."""
import json
import shutil

import av
import cv2
import numpy as np

from hadley_scene import CAT, CLIP, EVIDENCE, MEDIA, OUT, RAW, ROOT, camera, digest, h, pose_at, table

DEST = OUT/"station-wide"
TV = DEST/"tv"


def index():
    path = ROOT.parent/"AiRT2/public/15/indexes/surfaceTv.json"
    digest(path, h.read(EVIDENCE/"tv_audit.json")["sha256"])
    session, = [s for s in h.read(path) if any(row["id"] == CLIP for row in s["shots"])]
    edits = {row["id"]: row for row in table(CAT/"video/web.tsv")}
    with (EVIDENCE/"tv_trials.jsonl").open(encoding="utf8") as f:
        clips = {t["clip"]["id"]: t["clip"] for t in map(json.loads, f)}
    for shot in session["shots"]:
        name = shot["id"]
        edit, clip = edits[name], clips[name]
        if (edit["status"] != "approved" or edit["simulation"] != "0" or clip["offset"] != 0
                or shot["start"] != clip["start"] or clip["start"] != float(edit["get_start_s"])
                or clip["sha256"] != edit["sha256"]):
            raise ValueError(name)
        path = RAW/clip["file"]
        if not path.exists():
            path = TV/clip["file"]
            if not path.exists():
                shutil.copyfile(MEDIA/"video"/clip["file"], path)
        digest(path, clip["sha256"])
        yield shot, clip, path


def collect():
    TV.mkdir(exist_ok=True, parents=True)
    result = []
    for shot, clip, path in index():
        with av.open(str(path)) as f:
            stream = f.streams.video[0]
            for j, run in enumerate(shot["runs"]):
                duration = (len(run["poses"])-1)/4
                for t in np.arange(min(.25, duration/2), duration-.035, 2):
                    sec = (run["start"]-clip["start"])*clip["rate"]+t
                    f.seek(int(sec/stream.time_base), stream=stream)
                    frame = next(p for p in f.decode(stream) if p.time >= sec)
                    if frame.time-sec > .035:
                        raise ValueError((path, sec, frame.time))
                    get = clip["start"]+frame.time/clip["rate"]
                    pose, flags = pose_at(shot, get, clip["rate"])
                    image = cv2.resize(frame.to_ndarray(format="bgr24"), (640, 480))
                    k = len(result)
                    if not cv2.imwrite(str(TV/f"{k}.jpg"), image, [cv2.IMWRITE_JPEG_QUALITY, 94]):
                        raise OSError(k)
                    result.append(dict(id=k, clip=shot["id"], run=j, pts=frame.pts,
                                       time_base=str(stream.time_base), get=get,
                                       pose=pose.tolist(), flags=flags))
        print(path.name, len(result), flush=True)
    (DEST/"frames.json").write_text(json.dumps(result, separators=(",", ":"))+"\n", newline="\n")


if __name__ == "__main__":
    collect()
