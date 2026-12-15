"""Check staged T510105 MP3 timing against the held-out 649 and 107 windows."""
import argparse
from pathlib import Path
import subprocess

import numpy as np

from sg_105_tail import CACHE, HOLD, NAME, OUT, Tape, features, match, rows, save
from media import OUTPUT


def check(media):
    tracks = [14, 15, 18, 20, 21, 22]
    a = Tape(105, tracks)
    b = Tape(107, tracks[2:])
    pcm = np.memmap(CACHE/(NAME+".s16"), mode="r", dtype="<i2")
    report = []
    for ch in tracks:
        # Decode from the beginning so neither a seek table nor the bit
        # reservoir can affect alignment in these long, low-bitrate files.
        path = media/"T510105"/f"A15_T510105_CH{ch}.mp3"
        data = subprocess.check_output([
            "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
            "-ss", "54000", "-f", "s16le", "pipe:1",
        ])
        audio = np.frombuffer(data, dtype="<i2")

        def measure(source, get, query):
            first = round((get-a.starts[ch]-54000-5)*8000)
            t, peak, other = match(query, features(audio[first:first+80000].astype("f")/32768))
            report.append(dict(reference=source, ch=ch, get=get, late_s=t-5,
                               peak=peak, other=other))

        if ch in (14, 15):
            for r in rows(OUT/"649.tsv"):
                sec = float(r["file_s"])
                if (r["tape"] == a.name and int(r["channel"]) == ch and r["role"] == "test"
                        and any(i <= sec <= j for i, j in HOLD)):
                    start = round((sec-1)*8000)
                    measure("649", float(r["reference_get"]),
                            features(pcm[start:start+16000].astype("f")/32768))
        else:
            q = b.read(ch, 0, 870)
            for r in rows(OUT/"overlap.tsv"):
                if int(r["channel"]) == ch and r["role"] == "test" and r["trial_late_s"]:
                    j = int(r["t107_file_s"])-1
                    measure("107", float(r["reference_get"]), q[:, j*40:(j+2)*40])
            if ch == 18:
                for j in range(800, 840, 2):
                    measure("end", b.starts[ch]+j+1, q[:, j*40:(j+2)*40])
    save("delivered.tsv", report)
    for ref, expected in [("649", 26), ("107", 167), ("end", 20)]:
        selected = [r for r in report if r["reference"] == ref]
        if len(selected) != expected or any(abs(r["late_s"]) > .21 or r["peak"] < .55
                                            for r in selected):
            raise ValueError(f"Review {ref} results in {OUT/'delivered.tsv'}")
        print(ref, len(selected), "max absolute seconds", max(abs(r["late_s"]) for r in selected))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", type=Path, default=OUTPUT)
    check(parser.parse_args().media)
