"""Compare the matched component of the same held-out utterance at both row positions."""

import argparse
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import irig_rows as rows
import one_tape as ot


def projection(x, y, pos):
    """Peak bandpassed projection within 10 ms, normalized to the fixed donor."""
    i = round(pos * rows.RATE)
    if i < 80 or i + len(x) + 80 > len(y):
        return None
    section = y[i - 80 : i + len(x) + 80]
    cc = signal.correlate(section, x, mode="valid", method="fft")
    k = int(abs(cc).argmax())
    dot = abs(cc[k])
    xx = np.sum(x * x)
    yy = np.sum(section[k : k + len(x)] ** 2)
    return [float(dot / max(xx, 1e-18)), float(dot / max(np.sqrt(xx * yy), 1e-18)), k - 80]


def audit(folder, tape, work):
    root = folder.parent
    data = ot.read(root / "identity.json")
    evidence = ot.read(folder / "decisions.json")
    gap = evidence["gap_s"]
    channels = list(ot.post_channels(tape, work))
    if rows.inventory(tape, channels) != data or rows.key(data) != evidence["inputs"]:
        raise ValueError("Wrong row evidence")
    matches = ot.read(root / "speech-v1.json")
    if ot.digest(root / "speech-v1.json") != evidence["checkpoints"]["speech-v1.json"]:
        raise ValueError("Changed speech matches")
    filt = signal.butter(4, [550, 2850], fs=rows.RATE, btype="bandpass", output="sos")
    out = []
    waves = {}
    last = None
    for at, a, b, lag, score, rival, phrase, ta, tb in matches["matches"]:
        if last != at:
            waves.clear()
            last = at
        for c in (a, b):
            if c not in waves:
                rec = next(r for r in channels if r["channel"] == c)
                start = round((at - rec["origin_s"]) * rows.RATE)
                x = sf.read(rec["wav"], start=start, frames=rows.WINDOW * rows.RATE)[0]
                waves[c] = signal.sosfilt(filt, x)
        for donor, target, offset, t in ((a, b, lag, ta), (b, a, -lag, tb)):
            pos = min(max(t - at, 0.1), 6.9)
            i = round(pos * rows.RATE)
            template = waves[donor][i : i + rows.RATE]
            direct = projection(template, waves[target], pos + offset)
            if not direct or direct[1] < 0.35:
                continue
            for sign in (-1, 1):
                other = projection(template, waves[target], pos + offset + sign * gap)
                if other:
                    db = 20 * np.log10(max(other[0], 1e-12) / direct[0])
                    out.append([at, donor, target, phrase, offset, direct, sign, other, float(db)])
    result = {"decisions": rows.key(evidence), "script": ot.digest(Path(__file__)), "comparisons": out}
    ot.put(folder / f"copies-{result['script'][:12]}.json", ot.encoded(result))
    for c in sorted({r[2] for r in out}):
        hits = [r for r in out if r[2] == c and r[7][1] >= 0.3]
        print(
            c,
            len({r[0] for r in hits}),
            Counter(r[6] for r in hits),
            np.round(np.percentile([r[8] for r in hits], [10, 50, 90]), 1) if hits else "-",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--metadata-root", type=Path, default=ot.ROOT)
    p.add_argument("--work", type=Path)
    args = p.parse_args()
    name = ot.read(args.folder.parent / "identity.json")["tape"]
    selected = ot.Tape(args.metadata_root, name)
    audit(args.folder, selected, args.work or selected.default_work(ot.WORK_ROOT))
