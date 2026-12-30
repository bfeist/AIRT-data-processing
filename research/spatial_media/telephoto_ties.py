"""Match the narrow-lens sequences separately from the 60 mm camera."""
from concurrent.futures import ThreadPoolExecutor
import json
import cv2
import numpy as np

from overlap_survey import compare
from scan_survey import CACHE


if __name__=="__main__":
    cv2.setNumThreads(1)
    frames = sorted(json.loads(line)["id"] for line in (CACHE.parent/"tele.jsonl").read_text().splitlines())
    calibrated = [key for key in frames if int(np.load(CACHE/(key+".npz"))["count"])>=8]
    pairs = [(a,b) for i,a in enumerate(calibrated) for b in calibrated[i+1:i+3]
             if a[:8]==b[:8] and int(b[8:].rstrip("a"))-int(a[8:].rstrip("a"))<=2]
    with ThreadPoolExecutor(5) as pool:
        for row in pool.map(compare,pairs):
            if row:
                print(json.dumps(row,separators=(",",":")),flush=True)
