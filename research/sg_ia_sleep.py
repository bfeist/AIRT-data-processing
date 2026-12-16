"""Locate Apollo 15 IA sleep-period programme against the staged MOCR recordings.

Run with uv run python research/sg_ia_sleep.py. Outputs are review evidence only.
Use a fresh scratch directory after a source change. No GET anchors are published.
"""
from pathlib import Path
import csv
import json
import subprocess

import numpy as np
from scipy.stats import theilslopes

from sg_105_tail import CACHE, ROOT, RANGES, features, match

WORK = ROOT / ".local/airt15/sg-ia-567-568"
APOLLO = Path("N:/Projects/Apollo")
# IA source bounds and broad search centers from the reports, in seconds.
# 566 and 569 use the already retimed SG cache. 567 and 568 use raw IA audio.
GROUPS = [
    (566, 11330, 11460, 474130, "adjacent"),
    (567, 4130, 4320, 478397, "PAO 132:53"),
    (567, 6126, 6286, 480402, "PAO 133:27"),
    (567, 7265, 7269, 481547, "Endeavour"),
    (567, 7848, 7931, 482133, "PAO 133:55"),
    (568, 261, 392, 485633, "PAO 134:54"),
    (568, 4095, 4178, 489490, "PAO 135:58"),
    (568, 7700, 7741, 493117, "PAO 136:58"),
    (568, 10512, 10526, 495949, "Honeysuckle"),
    (569, 248, 275, 496716, "adjacent"),
    (569, 430, 482, 496898, "adjacent"),
]
WEB = {92: (34, 9800, 24600), 90: (15, 51000, 9670), 93: (15, 0, 9600)}


def decode(key, path, offset=0, duration=None):
    dest = WORK / f"{key}.s16"
    if not dest.is_file():
        temp = dest.with_suffix(".partial")
        trim = ["-ss", str(offset), "-t", str(duration)] if duration else []
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
                        *trim, "-ar", "8000", "-ac", "1", "-f", "s16le", "-y", str(temp)],
                       check=True)
        temp.replace(dest)
    if duration and dest.stat().st_size != duration * 16000:
        raise ValueError(dest)
    return np.memmap(dest, dtype="<i2", mode="r")


def section(x, start, duration):
    i = round(start*8000)
    if i < 0 or i+duration*8000 > len(x):
        raise ValueError(start)
    return features(x[i:i+duration*8000].astype("f") / 32768)


def flight_director():
    """Check relative tape placement with another feed near the reports."""
    import soundfile as sf

    def read(tape, first, duration):
        ch = {90: 24, 92: 13, 93: 25}[tape]
        number = 50 if tape == 92 else 7
        name = f"T5100{tape}"
        line, = [s.split("|") for s in RANGES.read_text().splitlines()
                 if s.startswith(name+"|") and int(s.split("|")[4]) == number]
        origin = float(line[5])-float(line[7])
        folder = Path("D:/Apollo_15_30-Track/final") / f"A15_{name}/CH{ch:02}"
        path, = folder.glob("*.wav")
        audio, rate = sf.read(path, start=round(8000*(first-origin)), frames=duration*8000,
                              dtype="float32")
        assert rate == 8000
        return features(audio)

    with (WORK/"fd.tsv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow("center hr1 get92 hr1_later_s peak other accepted".split())
        for est in (474165, 478410, 480430, 481548, 482120, 482615, 485700,
                    487350, 489510, 493120, 495950, 496730):
            source = read(92, est-60, 120)
            banks = [90, 93] if est == 487350 else [90 if est < 487350 else 93]
            for tape in banks:
                target = read(tape, est-90, 180)
                for i in range(0, 116, 3):
                    j, s, o = match(source[:, i*40:(i+3)*40], target)
                    writer.writerow([est, tape, est-60+i+1.5, round(j-30-i-1.5, 3),
                                     s, o, int(s >= .5 and s-o > .09)])


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    src = {n: decode(n, APOLLO/f"Mission Data/Apollo 15/Audio/Internet Archive/{n}-AAA.wav")
           for n in (567, 568)}
    for n in (566, 569):
        src[n] = np.memmap(CACHE/f"{n}-AAA.s16", mode="r", dtype="<i2")
    web = {}
    base = {}
    for tape, (channel, offset, length) in WEB.items():
        name = f"T5100{tape}"
        path = f"MOCR_audio/{name}/A15_{name}_CH{channel-30 if channel>30 else channel}.mp3"
        web[tape] = decode(tape, APOLLO/"media.apolloinrealtime.org/A15"/path, offset, length)
        line, = [line.split("|") for line in RANGES.read_text().splitlines()
                 if line.startswith(name+"|") and int(line.split("|")[4]) == channel]
        base[tape] = float(line[5])-float(line[7])+offset

    clips = json.loads((ROOT/"MISSION_DATA/15/catalog/sg_web/manifest.json").read_bytes())["segments"]
    records = []
    for n, lo, hi, est, label in GROUPS:
        audio = section(src[n], lo, hi-lo)
        for tape in [92, 90 if est < 487500 else 93]:
            if tape != 92 and label == "adjacent":
                continue
            first = est-80
            reference = section(web[tape], first-base[tape], hi-lo+160)
            if tape != 92:
                clip, = [s for s in clips if s["start"] <= est < s["end"]]
                assert f"T5100{tape}_CH15" in clip["file"]
                assert abs(clip["start"]-clip["offset"]-base[tape]+WEB[tape][1]) < .001
            rows = []
            for j in range(0, hi-lo-2, 2):
                mid = lo+j+1
                t, peak, other = match(audio[:, j*40:j*40+80], reference)
                rows.append([n, label, tape, mid, first+t, first+t-mid, peak, other])
            candidates = [r for r in rows if r[6] >= .5 and r[6]-r[7] >= .08]
            accepted = []
            if candidates:
                # Reject isolated false peaks. Require local clock agreement
                # with the median after removing the approximate speed error.
                speed = 0. if label == "adjacent" else .0055
                center = np.median([r[5]-speed*r[3] for r in candidates])
                accepted = [r for r in candidates if abs(r[5]-speed*r[3]-center) < .4]
                if len(accepted) < 2 and label != "Endeavour":
                    accepted = []
            for r in rows:
                records.append(r+[int(r in accepted)])
            print(n, label, tape, len(accepted), "of", len(rows),
                  [round(float(r[4]), 3) for r in (accepted[:1]+accepted[-1:])])
    with (WORK/"matches.tsv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow("reel report tape file_s get_s delta_s peak other accepted".split())
        writer.writerows(records)
    for n in (567, 568):
        pts = np.array([[r[3],r[4]] for r in records if r[0]==n and r[2]==92 and r[-1]])
        slope, intercept, *_ = theilslopes(pts[::2,1], pts[::2,0], method="joint")
        test = pts[1::2]
        errors = test[:,1]-intercept-slope*test[:,0]
        print(n, "relative only", slope, intercept, len(test), np.percentile(abs(errors), [50,95,100]))


if __name__ == "__main__":
    main()
    flight_director()
