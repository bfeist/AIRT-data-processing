"""Search all staged SG audio for edited calls using short spectral matches to CAPCOM.

Run after sg_media.py. This writes evidence under .local, never edits media.
"""

import argparse
import itertools
import json

import numpy as np
import torch
import torch.nn.functional as F
from sg_media import AUDIO, CATALOG
from sg_replay import CACHE, DRIFT, capcom, output_time
from sg_timeline import VOICE, get, table

WORK = CACHE / "pause-scan"
FPS = 40
WIDTH = 2 * FPS
HOP = FPS // 2
SECONDS = 900
BANDS = (12, 19, 26, 34, 44, 55, 68, 83, 100, 120, 145)


def descriptors(audio, device):
    """One 10-band, gain-normalized spectral-change vector per 25 ms."""
    audio = torch.as_tensor(audio, device=device, dtype=torch.float32)
    frames = F.pad(audio, (0, 200)).unfold(0, 400, 200)
    spectrum = torch.fft.rfft(
        frames * torch.hann_window(400, periodic=False, device=device)
    )
    power = spectrum.abs().square()
    y = torch.stack([power[:, i:j].sum(1) for i, j in itertools.pairwise(BANDS)])
    y = y.clamp_min_(1e-10).log_()
    avg = F.avg_pool1d(F.pad(y[None], (17, 17), mode="replicate"), 35, stride=1)[0]
    return (y - avg).clamp_(-2.5, 3).T.contiguous()


def reference(channel, device):
    """Cache in quarter hours so neighbouring searches reuse the same features."""
    root = WORK / str(channel)
    root.mkdir(exist_ok=True)

    def load(index):
        path = root / f"{index}.npy"
        if not path.exists():
            start = SECONDS * index
            x = capcom(start - 1, start + SECONDS + 1, channel)
            y = descriptors(x, device)[FPS:-FPS].half().cpu().numpy()
            temp = path.with_suffix(".part")
            with temp.open("wb") as f:
                np.save(f, y)
            temp.replace(path)
        return np.load(path)

    return load


def vectors(x, step):
    v = x.unfold(0, WIDTH, step).flatten(1)
    return F.normalize(v.float(), dim=1, eps=1e-5).half()


def search(query, ref, device):
    """Keep the best match and runner-up outside +/- 1 s for each 2 s query."""
    q = vectors(query, HOP)
    r = vectors(torch.as_tensor(ref, device=device), 1)
    results = []
    for batch in q.split(256):
        score = batch @ r.T
        best, j = score.max(1)
        exclusion = j[:, None] + torch.arange(-FPS, FPS + 1, device=device)
        score.scatter_(1, exclusion.clamp_(0, score.shape[1] - 1), -2.0)
        other = score.amax(1)
        results.append(
            torch.stack((j.float() / FPS, best.float(), other.float()), dim=1)
        )
    return torch.cat(results).cpu().numpy()


def sources():
    maps = json.loads(DRIFT.read_text())["reels"] + list(
        json.loads((CATALOG / "late_maps.json").read_text()).values()
    )
    for reel in maps:
        if not reel["segments"] or reel["reel"] == "583-AAA":
            continue
        yield (
            reel["reel"],
            [
                (output_time(reel, s["source_start_s"]), s["constant_s"])
                for s in reel["segments"]
            ],
        )
    voices = json.loads(VOICE.read_text())["tapes"]
    for r in table(AUDIO / "nara_retimed/segments.tsv"):
        v = voices[r["tape"][-7:]]
        c = get(r["get_start"]) - float(r["file_start_s"])
        default = c - (v["voice_late_s"] or 0)
        points = {0: default}
        for interval in v.get("intervals", []):
            if interval["get_to_s"] > c:
                points[max(0, interval["get_from_s"] - c)] = (
                    c - interval["voice_late_s"]
                )
                points[interval["get_to_s"] - c] = default
        yield r["tape"], sorted(points.items())


def run(name, points, refs, device):
    target = WORK / (name + ".tsv")
    if target.exists():
        return
    x = np.memmap(CACHE / (name + ".s16"), dtype="<i2", mode="r")
    count = 0
    tmp = target.with_suffix(".part")
    with tmp.open("w", newline="\n") as out:
        out.write("file_s\tbaseline_get\tchannel\tmatched_get\tscore\tnext_score\n")
        for k, (a, c) in enumerate(points):
            b = points[k + 1][0] if k + 1 < len(points) else len(x) / 8000
            b = min(b, len(x) / 8000)
            for first in range(round(a * 8000), round(b * 8000), SECONDS * 8000):
                last = min(first + (SECONDS + 2) * 8000, round(b * 8000))
                if last - first < 16000:
                    continue
                q = descriptors(x[first:last].astype("f") / 32768, device)
                g = first / 8000 + c
                left = int((g - 5400) // SECONDS)
                right = int((g + 1800) // SECONDS) + 1
                for ch, load in refs.items():
                    ref = np.concatenate([load(i) for i in range(left, right)])
                    if not ref.any():
                        continue
                    rows = search(q, ref, device)
                    for i in np.flatnonzero(
                        (rows[:, 1] >= 0.45) & (rows[:, 1] - rows[:, 2] >= 0.07)
                    ):
                        j, score, other = rows[i]
                        t = first / 8000 + i * HOP / FPS + 1
                        match = left * SECONDS + float(j) + 1
                        out.write(
                            f"{t:.3f}\t{t + c:.3f}\t{ch}\t{match:.3f}\t{score:.4f}\t{other:.4f}\n"
                        )
                        count += 1
    tmp.replace(target)
    print(name, count, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reel", nargs="*", type=int)
    args = parser.parse_args()
    WORK.mkdir(exist_ok=True, parents=True)
    device = torch.device("cuda")
    refs = {ch: reference(ch, device) for ch in (15, 14)}
    for name, points in sources():
        if not args.reel or int(name[-7:-4]) in args.reel:
            run(name, points, refs, device)


if __name__ == "__main__":
    main()
