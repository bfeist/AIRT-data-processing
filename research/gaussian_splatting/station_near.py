"""Check near-contemporaneous TV against every exposure without imposing a pose."""
import json
import cv2
import numpy as np

from hadley_scene import table
from station_pan import BASE, DEST


def run():
    cv2.setNumThreads(4)
    sift = cv2.SIFT_create(nfeatures=2000, contrastThreshold=.012)
    matcher = cv2.BFMatcher()
    frames = json.loads((DEST/"timed.json").read_bytes())
    times = np.array([r["get"] for r in frames])
    def features(img):
        gray = cv2.cvtColor(cv2.resize(img, (640, 480) if img.shape[0] == 480 else (960, 960),
                                      interpolation=3), cv2.COLOR_BGR2GRAY)
        gray = cv2.createCLAHE(clipLimit=3).apply(gray)
        kp, d = sift.detectAndCompute(gray, None)
        if d is None or len(d) < 2:
            return None
        return np.array([k.pt for k in kp], "f"), np.sqrt(d/(d.sum(1, keepdims=True)+1e-8))

    def mutual(a, b):
        if a is None or b is None:
            return []
        def pairs(x, y):
            return {(m.queryIdx, m.trainIdx) for m,n in matcher.knnMatch(x, y, k=2)
                    if m.distance < .79*n.distance}
        rows = sorted(pairs(a[1], b[1]) & {(j,i) for i,j in pairs(b[1], a[1])})
        return [[*a[0][i].tolist(), *b[0][j].tolist()] for i,j in rows]

    output, cache, contact = {}, {}, []
    for row in table(BASE/"scans.tsv"):
        name = row["id"]
        n = int(name[-5:])
        sec = sum(int(x)*s for x,s in zip(row["get"].split(":"), [3600,60,1]))
        best = np.argsort(abs(times-sec))
        still = cv2.imread(str(BASE/"images"/(name+".jpg")))
        a = features(still)
        index = int(best[0])
        info = dict(get=sec, nearest=index, delta=round(times[index]-sec, 3), candidates=[])
        for i in best[:12]:
            if abs(times[i]-sec) > 12:
                break
            if i not in cache:
                cache[i] = features(cv2.imread(str(DEST/"tv"/f"{i}.jpg")))
            matches = mutual(a, cache[i])
            info["candidates"].append(dict(id=int(i), matches=matches))
        if 12223 <= n <= 12232:
            tv = cv2.imread(str(DEST/"tv"/f"{index}.jpg"))
            pair = np.hstack([cv2.resize(still, (168, 168), interpolation=3),
                              cv2.resize(tv, (224, 168), interpolation=3)])
            cv2.putText(pair, f"{n}     {row['get']}    TV {times[index]-sec:+.1f}s",
                        (5, 159), 0, .5, (90, 184, 255), 1, cv2.LINE_AA)
            contact.append(pair)
        output[n] = info
    cv2.imwrite(str(DEST/"near.jpg"), np.vstack([np.hstack(contact[j:j+2]) for j in range(0, 10, 2)]))
    (DEST/"near.json").write_text(json.dumps(output, separators=(",", ":"))+"\n", newline="\n")
    q = sorted((len(p["matches"]), k, p["id"]) for k,v in output.items() for p in v["candidates"])
    print(len(q), q[-8:], sorted((x for x in q if x[1]>=12223))[-6:])


if __name__ == "__main__":
    run()
