"""Extract exact staged TV samples using the mission playback clock and verify the media."""
import argparse
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np

from exposure_catalog import CAT, ROOT, table, seconds
from station7 import MEDIA


def clock(t):
    h, rem = divmod(round(t,1),3600)
    m, s = divmod(rem,60)
    return f"{int(h):03d}:{int(m):02d}:{s:04.1f}"


def review(start, step, count, cols, width):
    folder = MEDIA / "video"
    clips=json.loads((folder/"videoClips.json").read_bytes())["clips"]
    rows={r["id"]:r for r in table(CAT/"video/web.tsv") if r["simulation"]=="0"}
    target=ROOT/".local/spatial/tv"
    target.mkdir(parents=True,exist_ok=True)
    name=start.replace(":","")
    height=round(width*.75)
    sheet=np.zeros(((count+cols-1)//cols*height,cols*width,3),np.uint8)
    times=np.arange(count)*step+seconds(start)
    for c in clips:
        active=np.where((times>=c["start"]) & (times<c["end"]))[0]
        if not len(active) or c["id"] not in rows:
            continue
        r=rows[c["id"]]
        if not r["source"].startswith("D"):
            continue
        assert abs(c["start"]-float(r["get_start_s"]))<.001
        assert abs(c["end"]-float(r["get_end_s"]))<.001
        assert abs(c["rate"]-(float(r["out_s"])-float(r["in_s"]))/(c["end"]-c["start"]))<.0001
        path=target/c["file"]
        if not path.exists():
            path.write_bytes((folder/c["file"]).read_bytes())
        with path.open("rb") as f:
            assert hashlib.file_digest(f,"sha256").hexdigest()==r["sha256"]
        cap=cv2.VideoCapture(str(path),cv2.CAP_FFMPEG)
        fps=cap.get(cv2.CAP_PROP_FPS)
        print(c["id"],c["start"],c["rate"],fps)
        for k in active:
            frame=round(((times[k]-c["start"])*c["rate"]+c["offset"])*fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame)
            ok,picture=cap.read()
            if not ok:
                continue
            pts=cap.get(cv2.CAP_PROP_POS_MSEC)/1000
            assert abs(pts-frame/fps)<.02
            rgb=cv2.resize(picture,(width,height),interpolation=cv2.INTER_AREA)
            time=clock(c["start"]+(pts-c["offset"])/c["rate"])
            cv2.putText(rgb,time,(3,17),cv2.FONT_HERSHEY_SIMPLEX,.45,(0,235,255),1,cv2.LINE_AA)
            y,x=divmod(k,cols)
            sheet[y*height:(y+1)*height,x*width:(x+1)*width]=rgb
        cap.release()
    cv2.imwrite(str(target/(name+".jpg")),sheet)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("start")
    ap.add_argument("step",type=float)
    ap.add_argument("count",type=int)
    ap.add_argument("cols",type=int)
    ap.add_argument("width",type=int)
    args=ap.parse_args()
    review(args.start,args.step,args.count,args.cols,args.width)
